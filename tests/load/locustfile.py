"""Load test for SPEC section 8: at least 50 concurrent users without noticeable delay.

Run against a server with the load-test data (`manage.py load_loadtest_data --users-file users.json`):

    LOADTEST_USERS=users.json locust -f tests/load/locustfile.py --host https://127.0.0.1:8443 \
        --headless -u 50 -r 10 -t 10m --csv results/run

Every virtual user logs in with its own account (password and two-step code), then works with think time.
The role mix follows the real group: 1 group admin, 2 group reviewers, 1 auditor, entity managers and entity users.
Not part of the pytest suite (the file name does not start with test_).
"""

import base64
import hashlib
import hmac
import json
import os
import random
import struct
import threading
import time
from html.parser import HTMLParser

from locust import HttpUser, between, events, task

# Think time between two clicks. Real users think longer; a short wait makes the test stricter.
WAIT = between(2, 6)
DATA = json.load(open(os.environ.get("LOADTEST_USERS", "users.json"), encoding="utf-8"))
GROUP = DATA["group_id"]
_lock = threading.Lock()
_free = {}  # role -> accounts not yet taken by a virtual user


def _take(role):
    with _lock:
        if not _free:
            for u in DATA["users"]:
                _free.setdefault(u["role"], []).append(u)
        if not _free.get(role):
            raise RuntimeError(f"Not enough load-test accounts with role {role}. Load more with --entity-users.")
        return _free[role].pop(0)


def totp(secret, at=None):
    """RFC 6238 code, as django-otp checks it (SHA-1, 30 seconds, 6 digits)."""
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    counter = int((at or time.time()) // 30)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = (struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{code:06d}"


class FormParser(HTMLParser):
    """Collects the fields of every form on a page: {action or id: {name: value}}, plus select options."""

    def __init__(self):
        super().__init__()
        self.forms, self.options, self._form, self._select, self._textarea = {}, {}, None, None, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "form":
            self._form = self.forms.setdefault(a.get("id") or a.get("action") or "", {})
        elif self._form is None:
            return
        elif tag == "input" and a.get("name") and a.get("type") not in ("checkbox", "submit", "button", "file"):
            self._form[a["name"]] = a.get("value", "")
        elif tag == "select" and a.get("name"):
            self._select = a["name"]
            self._form.setdefault(self._select, "")
            self.options.setdefault(self._select, [])
        elif tag == "option" and self._select:
            value = a.get("value", "")
            self.options[self._select].append(value)
            if "selected" in a or not self._form[self._select]:
                self._form[self._select] = value
        elif tag == "textarea" and a.get("name"):
            self._textarea = a["name"]
            self._form[self._textarea] = ""

    def handle_data(self, data):
        if self._textarea and self._form is not None:
            self._form[self._textarea] += data

    def handle_endtag(self, tag):
        if tag == "form":
            self._form = None
        elif tag == "select":
            self._select = None
        elif tag == "textarea":
            self._textarea = None


def parse(html):
    p = FormParser()
    p.feed(html)
    return p


class CsrdUser(HttpUser):
    abstract = True
    wait_time = WAIT
    role = None

    def on_start(self):
        # The server runs with secure cookies (CSRD_DEBUG=false), so the test uses https; a local test certificate is fine.
        self.client.verify = os.environ.get("LOADTEST_VERIFY_TLS", "true") != "false"
        self.client.headers["Origin"] = self.host.rstrip("/")  # browsers send it; Django's CSRF check needs it over https
        self.account = _take(self.role)
        self.entity = self.account["entity_id"]
        self.login()

    def login(self):
        page = self.client.get("/account/login/", name="login page")
        with self.client.post("/account/login/", name="login: password", catch_response=True, data={
            "csrfmiddlewaretoken": self._csrf(page.text), "email": self.account["email"], "password": DATA["password"],
        }) as r:
            if "/two-factor/verify/" not in r.url:
                r.failure(f"Password step did not lead to the code step: {r.url}")
                return
        with self.client.post("/account/two-factor/verify/", name="login: two-step code", catch_response=True, data={
            "csrfmiddlewaretoken": self._csrf(r.text), "code": totp(self.account["totp_secret"]),
        }) as r2:
            if "/account/" in r2.url:
                r2.failure(f"Two-step login failed: {r2.url}")

    @staticmethod
    def _csrf(html):
        marker = 'name="csrfmiddlewaretoken" value="'
        start = html.find(marker)
        return html[start + len(marker):html.find('"', start + len(marker))] if start >= 0 else ""

    def get(self, url, name):
        with self.client.get(url, name=name, catch_response=True) as r:
            if r.status_code != 200 or "/account/login/" in r.url:
                r.failure(f"{r.status_code} at {r.url}")
            return r

    def post_form(self, page_url, page_name, form_key, name, change=None):
        """Opens a page, takes one form as the browser would send it, changes some fields and posts it."""
        page = self.get(page_url, page_name)
        if page.status_code != 200:
            return None
        parsed = parse(page.text)
        form = parsed.forms.get(form_key)
        if form is None:
            return None
        data = dict(form)
        if change:
            change(data, parsed.options)
        with self.client.post(form_key if form_key.startswith("/") else page_url, data=data, name=name, catch_response=True) as r:
            if r.status_code != 200 or "/account/login/" in r.url:
                r.failure(f"{r.status_code} at {r.url}")
            return r


class EntityWork:
    """Tasks of entity managers and entity users on their own entity."""

    THEMES = ["E1", "E3", "E5", "G1", "S1"]

    def entity_page(self):
        self.get(f"/entities/{self.entity}/", "entity page")

    def open_grid(self):
        self.get(f"/data-request/entity/{self.entity}/topic/{random.choice(self.THEMES)}/", "grid: open")

    def save_grid(self):
        def change(data, options):
            numbers = [k for k in data if k.startswith("v-")]
            if numbers:
                data[random.choice(numbers)] = str(random.randint(1000, 90000))

        self.post_form(f"/data-request/entity/{self.entity}/topic/E1/", "grid: open", "grid", "grid: save E1", change)

    def scope3_page(self):
        self.get(f"/scope3/entity/{self.entity}/", "scope 3: open")

    def save_scope3_line(self):
        """The scope 3 grid (step 34): change one amount and save the grid."""
        def change(data, options):
            amounts = [k for k in data if k.startswith("a-")]
            if amounts:
                data[random.choice(amounts)] = f"{random.randint(100, 50000)},00"  # notation 1.234,56 (default)

        self.post_form(f"/scope3/entity/{self.entity}/", "scope 3: open", "grid", "scope 3: save amount", change)

    def results(self):
        self.get(f"/emissions/entity/{self.entity}/", "emissions: entity results")

    def review_page(self):
        self.get(f"/review/entity/{self.entity}/", "review: entity page")


class EntityUser(EntityWork, CsrdUser):
    role = "entity_user"
    weight = 3

    @task(3)
    def t_entity_page(self):
        self.entity_page()

    @task(6)
    def t_open_grid(self):
        self.open_grid()

    @task(4)
    def t_save_grid(self):
        self.save_grid()

    @task(2)
    def t_scope3(self):
        self.scope3_page()

    @task(1)
    def t_save_scope3(self):
        self.save_scope3_line()

    @task(1)
    def t_results(self):
        self.results()


class EntityManager(EntityWork, CsrdUser):
    role = "entity_manager"
    weight = 1

    @task(3)
    def t_entity_page(self):
        self.entity_page()

    @task(4)
    def t_open_grid(self):
        self.open_grid()

    @task(2)
    def t_save_grid(self):
        self.save_grid()

    @task(2)
    def t_scope3(self):
        self.scope3_page()

    @task(1)
    def t_save_scope3(self):
        self.save_scope3_line()

    @task(2)
    def t_results(self):
        self.results()

    @task(2)
    def t_review(self):
        self.review_page()

    @task(1)
    def t_submit_g1(self):
        # Usually refused because G1 is not complete: the tool then shows a message. A real submission locks G1 only.
        self.post_form(f"/entities/{self.entity}/", "entity page", f"/entities/{self.entity}/submit/G1/", "submit theme G1")


class GroupReviewer(CsrdUser):
    role = "group_reviewer"
    fixed_count = 2

    def _entity(self):
        return random.choice([u["entity_id"] for u in DATA["users"] if u["entity_id"]])

    @task(4)
    def review_entity(self):
        self.get(f"/review/entity/{self._entity()}/", "review: entity page")

    @task(2)
    def comment(self):
        entity = self._entity()

        def change(data, options):
            data["target"] = (options.get("target") or [""])[-1]
            data["text"] = "Please check this value against the invoice."

        self.post_form(f"/review/entity/{entity}/", "review: entity page", f"/review/entity/{entity}/comment/", "review: add comment", change)

    @task(2)
    def group_review(self):
        self.get(f"/review/group/{GROUP}/", "review: group overview")

    @task(2)
    def group_results(self):
        self.get(f"/emissions/group/{GROUP}/", "emissions: group overview")

    @task(2)
    def entity_results(self):
        self.get(f"/emissions/entity/{self._entity()}/", "emissions: entity results")

    @task(1)
    def export(self):
        self.get(f"/facts/entity/{self._entity()}/export.csv", "export: entity CSV")


class Auditor(CsrdUser):
    role = "auditor"
    fixed_count = 1

    @task(3)
    def audit_log(self):
        self.get(f"/audit/{GROUP}/", "audit trail")

    @task(1)
    def audit_export(self):
        self.get(f"/audit/{GROUP}/export/", "export: audit trail CSV")

    @task(1)
    def group_export(self):
        self.get(f"/facts/group/{GROUP}/export.csv", "export: group CSV")

    @task(2)
    def group_results(self):
        self.get(f"/emissions/group/{GROUP}/", "emissions: group overview")


class GroupAdmin(CsrdUser):
    role = "group_admin"
    fixed_count = 1

    @task(1)
    def run_calculation(self):
        page = self.get(f"/emissions/group/{GROUP}/", "emissions: group overview")
        with self.client.post(f"/emissions/group/{GROUP}/run/", data={"csrfmiddlewaretoken": self._csrf(page.text)},
                              name="calculation run (25 entities)", catch_response=True) as r:
            if r.status_code != 200:
                r.failure(f"{r.status_code} at {r.url}")

    @task(3)
    def overviews(self):
        url, name = random.choice([
            (f"/data-request/group/{GROUP}/", "data request: group progress"),
            (f"/review/group/{GROUP}/", "review: group overview"),
            (f"/emissions/group/{GROUP}/workforce/", "workforce: group"),
            (f"/emissions/group/{GROUP}/business-conduct/", "business conduct: group"),
            (f"/emissions/group/{GROUP}/water/", "water: group"),
            (f"/groups/{GROUP}/entities/", "entities list"),
            (f"/dma/{GROUP}/", "double materiality"),
        ])
        self.get(url, name)

    @task(1)
    def home(self):
        self.get("/", "home")


@events.init_command_line_parser.add_listener
def _(parser):
    parser.add_argument("--loadtest-seed", type=int, default=2026, help="Random seed, so runs are comparable.")


@events.test_start.add_listener
def _seed(environment, **kwargs):
    random.seed(environment.parsed_options.loadtest_seed if environment.parsed_options else 2026)
