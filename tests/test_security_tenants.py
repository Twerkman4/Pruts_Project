"""Security audit (13 Dec 2026): customer A can never see, change, export or infer data of customer B.

Two test customers (tenants), both fictional, from tests/fixtures/step02.json:
- customer A: "Other Test Tenant" (group "Other Group", entity "Other Entity N.V.", user other_admin)
- customer B: "Demo Manufacturing Tenant" (group Northwind, entities A and B, users for every role), filled with
  a DMA, a data request, answers, sites, scope 3 lines, a calculation run, disclosures, a comment and evidence files.

The sweep tests call EVERY url of the tool with the ids of the other customer, as GET and as POST, and check that
(1) the answer is a refusal, (2) the answer contains no name of the other customer, and (3) nothing in the database
of the other customer changed. They run in both directions and also without login.

Tests marked xfail(strict=True) prove a weakness that exists today (see docs/security-audit-2026-12-13.md). They pass
as "xfailed". When the weakness is fixed the test passes, pytest reports XPASS as a failure, and the marker must go.
"""

import json
from datetime import date, timedelta

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core import serializers
from django.core.files.uploadedfile import SimpleUploadedFile
from django.apps import apps
from django.test import Client
from django.urls import URLPattern, URLResolver, get_resolver, reverse

from accounts.models import RoleAssignment, User
from attachments.services import store_attachment
from audit.models import AuditLogEntry
from calculations import services as calc
from disclosures import services as disclosure_services
from disclosures.models import Policy, Target, TargetValue
from materiality.models import IRO, SubTopicAssessment
from review import services as review_services
from tenancy.models import ConsolidationUnit, Entity, PeriodStatus, ReportingGroup, Tenant
from tests.test_calculations import answered, period, request_  # noqa: F401  (pytest fixtures)
from tests.test_scope3 import amounts, group, short_list  # noqa: F401  (pytest fixtures)

# Tables that may change during an attack without harm: the log of refusals, sessions, the 2FA counters of the
# attacker's own device.
IGNORED_MODELS = {"audit.auditlogentry", "sessions.session", "otp_totp.totpdevice", "otp_static.staticdevice",
                  "otp_static.statictoken", "contenttypes.contenttype", "auth.permission"}

ALLOWED_STATUS = {403, 404, 405}


def _snapshot():
    """Every row of every business table, as JSON. Used to prove that an attack changed nothing."""
    out = {}
    for model in apps.get_models():
        if model._meta.label_lower in IGNORED_MODELS:
            continue
        out[model._meta.label_lower] = serializers.serialize("json", model._base_manager.order_by("pk"))
    return out


def _diff(before, after):
    return sorted(k for k in before if before[k] != after.get(k))


def _all_patterns():
    def walk(patterns, prefix=""):
        for p in patterns:
            if isinstance(p, URLResolver):
                yield from walk(p.url_patterns, f"{prefix}{p.namespace}:" if p.namespace else prefix)
            elif isinstance(p, URLPattern) and p.name:
                yield f"{prefix}{p.name}", p

    return list(walk(get_resolver().url_patterns))


def _upload(name="invoice.pdf"):
    return SimpleUploadedFile(name, b"%PDF-1.4 fictional evidence", content_type="application/pdf")


@pytest.fixture
def storage(settings, tmp_path):
    settings.STORAGES = {**settings.STORAGES, "default": {"BACKEND": "django.core.files.storage.FileSystemStorage",
                                                          "OPTIONS": {"location": str(tmp_path)}}}


@pytest.fixture
def customer_b(fx, amounts, storage):  # noqa: F811
    """Customer B (Northwind) with data in every module. Returns the ids an attacker would try."""
    admin = fx.users["admin"]
    northwind = fx.groups["northwind"]
    period_ = fx.periods[("northwind", "fy2026")]
    entity = fx.entities["A"]
    unit = ConsolidationUnit.objects.create(group=northwind, name="Northwind Holding Secret Unit")
    entity.unit = unit
    entity.save(update_fields=["unit"])
    item = SubTopicAssessment.objects.filter(assessment__group=northwind).order_by("id").first()
    iro = IRO.objects.create(item=item, description="Northwind secret IRO", iro_type="risk",
                             value_chain_location="own_operations", time_horizon="short")
    section = disclosure_services.start_section(admin, northwind, period_, "E1")
    policy = Policy.objects.create(section=section, name="Northwind secret policy", key_contents="x", scope="x")
    target = Target.objects.create(section=section, name="Northwind secret target", relation_to_policies="x",
                                   metric_kind="absolute", unit="t CO2e", scope_description="x", methodology="x",
                                   required_by_law=False, science_based=False)
    value = TargetValue.objects.create(target=target, kind="baseline", year=2025, value="100")
    from datarequests.models import Answer, Site
    from scope3.models import SpendLine

    answer = Answer.objects.filter(entity=entity).order_by("id").first()
    evidence = store_attachment(fx.users["user_a"], entity, _upload(), period=period_, linked=answer)
    comment = review_services.add_comment(fx.users["reviewer"], entity, "Northwind secret comment")
    calc.run_calculation(admin, northwind)
    ids = {
        "group_id": northwind.id,
        "entity_id": entity.id,
        "period_id": period_.id,
        "user_id": fx.users["user_a"].id,
        "assignment_id": RoleAssignment.objects.filter(group=northwind).order_by("id").first().id,
        "unit_id": unit.id,
        "item_id": item.id,
        "iro_id": iro.id,
        "attachment_id": evidence.id,
        "rq_id": answer.requested_question_id,
        "site_id": Site.objects.filter(entity=entity).order_by("id").first().id,
        "answer_id": answer.id,
        "sc_id": northwind.spend_categories.order_by("id").first().id,
        "line_id": SpendLine.objects.filter(entity=entity).order_by("id").first().id,
        "comment_id": comment.id,
        "value_id": value.id,
        # Text parts of urls.
        "theme": "E1", "topic": "E1", "code": "E1-1", "kind": "policies", "status": "closed", "version": "v1",
        "number": 1,
    }
    return {"ids": ids, "policy": policy.id, "target": target.id,
            "markers": ["Northwind", "northwind.example", "Machining", "Antriebe", "secret"]}


@pytest.fixture
def customer_a_ids(fx):
    other = fx.groups["othergroup"]
    return {
        "group_id": other.id,
        "entity_id": fx.entities["X"].id,
        "period_id": fx.periods[("othergroup", "fy2026")].id,
        "user_id": fx.users["other_admin"].id,
        "assignment_id": RoleAssignment.objects.filter(group=other).first().id,
        "theme": "E1", "topic": "E1", "code": "E1-1", "kind": "policies", "status": "closed", "version": "v1",
        "number": 1,
    }


# Endpoints that carry no id of a customer: the attacker's own login, menu and preferences.
OWN_ACCOUNT_URLS = {"core:home", "core:select_period", "accounts:login", "accounts:logout", "accounts:toggle_entities",
                    "accounts:number_format", "accounts:password_change", "accounts:settings", "accounts:recovery_codes", "accounts:tour",
                    "accounts:tour_done", "accounts:logout_all",
                    "accounts:two_factor_setup",
                    "accounts:two_factor_verify"}

POST_DATA = {"name": "Hacked", "reason": "hack", "text": "hack", "status": "closed", "email": "x@x.example",
             "full_name": "X", "role": "group_admin", "country": "NL", "local_currency": "EUR", "amount": "1",
             "currency": "EUR", "description": "hack", "start_date": "2027-01-01", "end_date": "2027-12-31",
             "esrs_version": "x", "deadline": "2027-03-31", "value": "1", "confirm": "on"}


def _sweep(client, ids, markers, allowed=ALLOWED_STATUS, extra=None):
    """Call every url with these ids. Returns the problems found (empty list: safe)."""
    problems, tried = [], 0
    for name, pattern in _all_patterns():
        if name in OWN_ACCOUNT_URLS:
            continue
        params = list(pattern.pattern.regex.groupindex)
        if any(p not in ids for p in params):
            problems.append(f"{name}: no test id for {params}")
            continue
        url = reverse(name, kwargs={p: ids[p] for p in params})
        for query in ("", "?theme=E1&scope=u1&unit=1"):
            for method in ("get", "post"):
                tried += 1
                response = getattr(client, method)(url + query, POST_DATA if method == "post" else None)
                if response.status_code not in allowed:
                    problems.append(f"{method.upper()} {url}{query} -> {response.status_code}")
                    continue
                if response.status_code == 302 and "/account/login/" not in response["Location"]:
                    problems.append(f"{method.upper()} {url}{query} -> redirect to {response['Location']}")
                text = response.content.decode("utf-8", errors="replace") + json.dumps(dict(response.headers))
                for marker in markers:
                    if marker.lower() in text.lower():
                        problems.append(f"{method.upper()} {url}{query} shows '{marker}'")
    assert tried > 100, tried  # every url with an id, two methods, with and without query
    return problems


# 1. Every url, customer A against customer B ------------------------------------------------------------------------

def test_customer_a_cannot_read_change_or_delete_anything_of_customer_b(fx, client_for, customer_b):
    attacker = client_for(fx.users["other_admin"])
    before = _snapshot()
    problems = _sweep(attacker, customer_b["ids"], customer_b["markers"])
    assert problems == []
    assert _diff(before, _snapshot()) == []


def test_customer_b_cannot_read_change_or_delete_anything_of_customer_a(fx, client_for, customer_a_ids):
    clients = {key: client_for(fx.users[key]) for key in ("admin", "auditor", "manager_a")}
    before = _snapshot()
    for key, client in clients.items():
        problems = [p for p in _sweep(client, customer_a_ids, ["Other Group", "Other Entity",
                                                                                     "other.example"])
                    if "no test id" not in p]  # customer A has no data for the other ids
        assert problems == [], key
    assert _diff(before, _snapshot()) == []


def test_without_login_nothing_of_customer_b_is_shown(fx, customer_b):
    before = _snapshot()
    problems = _sweep(Client(), customer_b["ids"], customer_b["markers"], allowed=ALLOWED_STATUS | {302})
    assert problems == []
    assert _diff(before, _snapshot()) == []


def test_every_page_except_login_needs_a_logged_in_user(fx, customer_b):
    """F1 fix: Django's LoginRequiredMiddleware. A view that forgets its own check is still closed without login."""
    client, open_pages = Client(), []
    for name, pattern in _all_patterns():
        params = list(pattern.pattern.regex.groupindex)
        url = reverse(name, kwargs={p: customer_b["ids"][p] for p in params})
        for method in ("get", "post"):
            response = getattr(client, method)(url)
            redirected = response.status_code == 302 and response["Location"].startswith(reverse("accounts:login"))
            if not redirected:
                open_pages.append(f"{method.upper()} {name} -> {response.status_code}")
    assert open_pages == ["GET accounts:login -> 200", "POST accounts:login -> 200"]


def test_the_tenant_is_never_taken_from_the_browser(fx, client_for, customer_b):
    """A form field 'tenant' or 'group' in the request does not move the user to another customer."""
    client = client_for(fx.users["other_admin"])
    own = fx.groups["othergroup"]
    response = client.post(reverse("tenancy:entity_list", args=[own.id]),
                           {"name": "Planted", "country": "NL", "local_currency": "EUR",
                            "tenant": fx.tenants["main"].id, "group": fx.groups["northwind"].id})
    assert response.status_code in (200, 302)
    planted = Entity.objects.get(name="Planted")
    assert planted.group_id == own.id and planted.group.tenant_id == fx.tenants["other"].id
    # The period choice in the top bar names a group: another customer's group is refused.
    response = client.post(reverse("core:select_period"), {"group": fx.groups["northwind"].id,
                                                           "period": customer_b["ids"]["period_id"]})
    assert response.status_code == 403
    assert "periods" not in client.session


def test_new_users_always_get_the_tenant_of_the_group_admin(fx, client_for):
    client = client_for(fx.users["other_admin"])
    client.post(reverse("tenancy:user_list", args=[fx.groups["othergroup"].id]),
                {"email": "new.user@other.example", "full_name": "New", "tenant": fx.tenants["main"].id})
    assert User.objects.get(email="new.user@other.example").tenant_id == fx.tenants["other"].id


def test_role_in_another_customer_cannot_be_given(fx):
    """The database model refuses a role of customer A's user in customer B's group."""
    from django.core.exceptions import ValidationError

    assignment = RoleAssignment(user=fx.users["other_admin"], role="group_admin", group=fx.groups["northwind"])
    with pytest.raises(ValidationError):
        assignment.full_clean()


# 2. Weaknesses found (xfail strict: the test shows the weakness until it is fixed) -----------------------------------

EXPORT_URLS = ["facts:group_export", "facts:group_export_xlsx"]
ENTITY_EXPORT_URLS = ["facts:entity_export", "facts:entity_export_xlsx"]


def _close_all_periods(group):
    group.periods.update(status=PeriodStatus.CLOSED)


@pytest.mark.parametrize("who", ["other_customer", "anonymous"])
def test_exports_refuse_other_customer_when_no_period_is_open(fx, client_for, customer_b, who):
    northwind = fx.groups["northwind"]
    _close_all_periods(northwind)
    client = client_for(fx.users["other_admin"]) if who == "other_customer" else Client()
    leaks = []
    for name in EXPORT_URLS:
        response = client.get(reverse(name, args=[northwind.id]))
        body = response.content.decode("latin-1") + response.get("Content-Disposition", "")
        if response.status_code == 200 or "northwind" in body.lower():
            leaks.append((name, response.status_code, response.get("Content-Disposition")))
    for name in ENTITY_EXPORT_URLS:
        response = client.get(reverse(name, args=[fx.entities["A"].id]))
        if response.status_code == 200:
            leaks.append((name, response.status_code, response.get("Content-Disposition")))
    assert leaks == []


def test_audit_log_of_customer_a_never_shows_names_of_customer_b(fx, client_for, customer_b):
    attacker = client_for(fx.users["other_admin"])
    attacker.get(reverse("tenancy:entity_list", args=[fx.groups["northwind"].id]))
    attacker.get(reverse("submissions:entity_detail", args=[fx.entities["A"].id]))
    own = fx.groups["othergroup"]
    page = attacker.get(reverse("audit:audit_log", args=[own.id])).content.decode()
    csv = attacker.get(reverse("audit:audit_export", args=[own.id])).content.decode("utf-8-sig")
    labels = list(AuditLogEntry.objects.filter(tenant=fx.tenants["other"]).values_list("object_label", flat=True))
    assert "Northwind" not in page and "Northwind" not in csv
    assert not [label for label in labels if "Northwind" in label]
    refused = AuditLogEntry.objects.filter(tenant=fx.tenants["other"], action="access_denied").order_by("id")
    assert [(e.new_value["object_type"], e.new_value["object_id"]) for e in refused] == [
        ("tenancy.ReportingGroup", str(fx.groups["northwind"].id)), ("tenancy.Entity", str(fx.entities["A"].id))]


def test_other_customer_ids_cannot_be_told_apart_from_free_ids(fx, client_for, customer_b):
    attacker = client_for(fx.users["other_admin"])
    existing = attacker.get(reverse("submissions:entity_detail", args=[fx.entities["A"].id])).status_code
    free = attacker.get(reverse("submissions:entity_detail", args=[999_999])).status_code
    assert existing == free


def test_audit_page_counts_only_own_entries(fx, client_for, customer_b):
    own = fx.groups["othergroup"]
    own_count = AuditLogEntry.objects.filter(tenant=fx.tenants["other"]).count()
    total = AuditLogEntry.objects.count()
    assert total > own_count
    import re

    page = client_for(fx.users["other_admin"]).get(reverse("audit:audit_log", args=[own.id])).content.decode()
    shown = int(re.search(r"Check passed: ([\d.,]+) entries", page).group(1).replace(".", "").replace(",", ""))
    assert shown <= AuditLogEntry.objects.filter(tenant=fx.tenants["other"]).count()


def test_deactivated_customer_is_locked_out(fx, client_for):
    client = client_for(fx.users["other_admin"])
    Tenant.objects.filter(pk=fx.tenants["other"].pk).update(is_active=False)
    response = client.get(reverse("tenancy:entity_list", args=[fx.groups["othergroup"].id]))
    assert response.status_code in (302, 403)


def test_database_has_no_row_level_security(db):
    """F6 (documents today's state): no table has PostgreSQL row-level security. Separation is in Python only.
    Change this test when RLS is added."""
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                       "WHERE n.nspname = 'public' AND c.relkind = 'r' AND c.relrowsecurity")
        assert cursor.fetchone()[0] == 0


def test_database_user_of_the_tests_can_bypass_everything(db):
    """F6 (documents the local and CI set-up): the app connects as owner/superuser, which would bypass RLS and could
    switch off the append-only triggers of the audit log. Production must use a separate role."""
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user")
        bypass = cursor.fetchone()[0]
        cursor.execute("SELECT count(*) FROM pg_tables WHERE schemaname = 'public' AND tableowner = current_user")
        owns = cursor.fetchone()[0]
    assert bypass or owns > 0


# 3. Within one customer: entities, sub-consolidations and groups -----------------------------------------------------

def test_entity_user_gets_no_totals_or_consolidation_of_the_group(fx, client_for, customer_b):
    """An entity user sees only the own entity, also in totals, exports and consolidated views."""
    northwind = fx.groups["northwind"]
    client = client_for(fx.users["user_a"])
    for name in ["facts:group_export", "facts:group_export_xlsx", "facts:compare", "facts:compare_export",
                 "facts:accounts", "facts:statement_docx", "calculations:overview", "scope3:overview",
                 "review:group", "review:quality", "datarequests:overview", "audit:audit_log", "esrs:overview"]:
        for query in ("", f"?scope=e{fx.entities['B'].id}", f"?unit={customer_b['ids']['unit_id']}"):
            assert client.get(reverse(name, args=[northwind.id]) + query).status_code == 403, (name, query)
    for name in ["facts:entity_export", "facts:entity_export_xlsx", "calculations:entity",
                 "scope3:entity", "review:entity", "submissions:entity_detail", "calculations:water_entity"]:
        assert client.get(reverse(name, args=[fx.entities["B"].id])).status_code == 403, name
    own = client.get(reverse("facts:entity_export", args=[fx.entities["A"].id]))
    assert own.status_code == 200 and "Antriebe" not in own.content.decode("utf-8-sig")


@pytest.fixture
def second_group(fx):
    """A second group (for example a separate sub-holding) in the same customer, with its own group admin."""
    tenant = fx.tenants["main"]
    group2 = ReportingGroup.objects.create(tenant=tenant, name="Second Group", country="NL", reporting_currency="EUR")
    admin2 = User.objects.create_user(email="admin2@second.example", tenant=tenant, full_name="Admin Two",
                                      password=fx.password, must_change_password=False)
    from django_otp.plugins.otp_totp.models import TOTPDevice

    TOTPDevice.objects.create(user=admin2, name="Fixture authenticator", confirmed=True)
    RoleAssignment.objects.create(user=admin2, role="group_admin", group=group2, valid_from=date(2026, 1, 1))
    return group2, admin2


def test_group_admin_cannot_take_over_a_user_of_another_group(fx, client_for, second_group):
    group2, admin2 = second_group
    client = client_for(admin2)
    victim = fx.users["admin"]  # group admin of Northwind
    responses = [
        client.get(reverse("tenancy:user_detail", args=[group2.id, victim.id])).status_code,
        client.post(reverse("tenancy:user_reset_two_factor", args=[group2.id, victim.id])).status_code,
        client.post(reverse("tenancy:user_reset_password", args=[group2.id, victim.id])).status_code,
    ]
    victim.refresh_from_db()
    assert not victim.must_change_password
    assert responses == [404, 404, 404]


def test_consultant_with_roles_in_two_groups_is_reset_by_neither_group_admin(fx, client_for, second_group):
    group2, admin2 = second_group
    consultant = fx.users["reviewer"]
    RoleAssignment.objects.create(user=consultant, role="group_admin", group=group2, valid_from=date(2026, 1, 1))
    from accounts import services as account_services
    from access.policy import AccessDenied

    for admin, group in ((fx.users["admin"], fx.groups["northwind"]), (admin2, group2)):
        with pytest.raises(AccessDenied):
            account_services.reset_password(admin, group, consultant)
        with pytest.raises(AccessDenied):
            account_services.reset_two_factor(admin, group, consultant)
        page = client_for(admin).get(reverse("tenancy:user_detail", args=[group.id, consultant.id]))
        assert page.status_code == 200 and "Only support can change the login" in page.content.decode()
    consultant.refresh_from_db()
    assert not consultant.must_change_password


def test_group_admin_still_resets_own_users_and_new_users(fx, second_group):
    from accounts import services as account_services

    account_services.reset_password(fx.users["admin"], fx.groups["northwind"], fx.users["user_a"])
    group2, admin2 = second_group
    new_user, _ = account_services.create_user(admin2, group2, "new@second.example", "New")
    account_services.reset_two_factor(admin2, group2, new_user)  # no role yet: the admin may still help
    account_services.assign_role(admin2, new_user, "group_reviewer", group2)
    from access.policy import AccessDenied

    with pytest.raises(AccessDenied):  # now in group 2: the admin of Northwind may not add a role
        account_services.assign_role(fx.users["admin"], new_user, "group_reviewer", fx.groups["northwind"])


def test_audit_log_shows_only_the_own_group(fx, client_for, customer_b, second_group):
    group2, admin2 = second_group
    page = client_for(admin2).get(reverse("audit:audit_log", args=[group2.id])).content.decode()
    assert "Northwind" not in page and "northwind.example" not in page


def test_group_admin_cannot_open_data_of_another_group_of_the_same_customer(fx, client_for, customer_b, second_group):
    group2, admin2 = second_group
    client = client_for(admin2)
    ids = customer_b["ids"]
    for name, args in [("tenancy:entity_list", [ids["group_id"]]), ("submissions:entity_detail", [ids["entity_id"]]),
                       ("facts:group_export_xlsx", [ids["group_id"]]), ("review:entity", [ids["entity_id"]]),
                       ("tenancy:role_remove", [group2.id, ids["assignment_id"]])]:
        method = client.post if name.endswith("remove") else client.get
        assert method(reverse(name, args=args)).status_code in (403, 404), name


def test_auditor_with_expired_end_date_has_no_access(fx, client_for):
    auditor = fx.users["auditor"]
    RoleAssignment.objects.filter(user=auditor).update(valid_until=date.today() - timedelta(days=1))
    response = client_for(auditor).get(reverse("audit:audit_log", args=[fx.groups["northwind"].id]))
    assert response.status_code == 403


def test_evidence_files_are_stored_per_tenant_and_have_no_public_link(fx, customer_b):
    """Files get a key with the tenant; the tool has no download url, so no link can be guessed or shared."""
    from attachments.models import Attachment

    attachment = Attachment.objects.get(pk=customer_b["ids"]["attachment_id"])
    assert attachment.storage_key.startswith(f"tenant-{fx.tenants['main'].id}/")
    assert not [n for n, _ in _all_patterns() if "download" in n or "attachment" in n and "delete" not in n]
    assert ContentType.objects.get_for_id(attachment.linked_type_id).model == "answer"


def test_debug_is_off_by_default_in_settings():
    import subprocess, sys, os

    env = {k: v for k, v in os.environ.items() if k != "CSRD_DEBUG"}
    env.update(CSRD_SECRET_KEY="x", CSRD_DB_PASSWORD="x")
    code = "import django.conf; from config import settings; print(settings.DEBUG)"
    out = subprocess.run([sys.executable, "-c", code], cwd="src", env={**env, "PYTHONPATH": "src"}, capture_output=True, text=True)
    assert out.stdout.strip() == "False", out.stderr


def test_debug_is_refused_on_a_public_host():
    import subprocess, sys, os

    env = {**os.environ, "CSRD_DEBUG": "true", "CSRD_ALLOWED_HOSTS": "tool.example.com", "PYTHONPATH": "src"}
    out = subprocess.run([sys.executable, "-c", "from config import settings"], env=env, capture_output=True, text=True)
    assert out.returncode != 0 and "only allowed with local hosts" in out.stderr


def test_each_tenant_has_its_own_hash_chain(fx, customer_b):
    from audit.services import verify_chain

    assert verify_chain().ok
    for tenant in fx.tenants.values():
        assert verify_chain(tenant).ok
    first_other = AuditLogEntry.objects.filter(tenant=fx.tenants["other"]).order_by("id").first()
    assert first_other is None or first_other.previous_hash == "0" * 64


def test_audit_entries_store_the_group(fx):
    from audit import services

    entry = services.record("update", actor=fx.users["admin"], obj=fx.entities["A"])
    assert entry.group_id == fx.entities["A"].group_id
