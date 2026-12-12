"""Manual check: two users fill the same empty cell at the same moment (docs/load-test.md).

Needs the load-test data (`manage.py load_loadtest_data`). Run from the repository root:

    CSRD_DEBUG=true python tests/load/race_same_cell.py /path/to/users.json

Each try adds a new site, so the cell is empty, and two threads with their own database connection save it at once.
Expected: every save succeeds and the cell has one answer. Before the fix, about 4 in 10 tries ended in an
IntegrityError (a 500 error on the screen). Not part of the pytest suite: a test with real threads needs committed
data, and the append-only audit log cannot be emptied afterwards.
"""

import json
import os
import sys
import threading

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from django.db import connection  # noqa: E402

from accounts.models import User  # noqa: E402
from datarequests import services as dr  # noqa: E402
from datarequests.models import Answer  # noqa: E402

TRIES = 10


def main(users_file):
    data = json.load(open(users_file, encoding="utf-8"))
    emails = [u["email"] for u in data["users"] if u["role"] == "entity_user"][:2]
    users = [User.objects.get(email=e) for e in emails]
    entity = users[0].role_assignments.first().entity
    rq = dr.current_request(entity.group).requested_questions.get(question__key="E1_3")
    results = []
    for attempt in range(TRIES):
        site = dr.add_site(users[0], entity, f"Race site {os.getpid()}-{attempt}", "office", entity.country)
        barrier = threading.Barrier(2)

        def save(user, value):
            try:
                barrier.wait(timeout=10)
                dr.save_answer(user, entity, rq, site=site, value=value)
                results.append("ok")
            except Exception as exc:  # noqa: BLE001 - report every error
                results.append(type(exc).__name__)
            finally:
                connection.close()

        threads = [threading.Thread(target=save, args=(u, str(100 + i))) for i, u in enumerate(users)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        assert Answer.objects.filter(requested_question=rq, entity=entity, site=site).count() == 1
    errors = [r for r in results if r != "ok"]
    print(f"{results.count('ok')} saves ok, {len(errors)} errors {errors}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
