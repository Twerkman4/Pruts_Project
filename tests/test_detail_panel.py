"""Side panel history, audit log CSV and no inline styles (refactor step 5, tasks/step-20-detail-panel.md)."""

import pathlib

import pytest
from django.urls import reverse

from audit.models import AuditLogEntry
from datarequests import services
from tests.test_datarequests import media, period, request_a, rq, site_a  # noqa: F401 (shared scenario)

TEMPLATES = pathlib.Path(__file__).resolve().parents[1] / "src" / "templates"


def _page(fx, client_for, user_key, request_a, site_a):  # noqa: F811
    url = reverse("datarequests:question_site", args=[fx.entities["A"].id, rq(request_a, "E1_1").id, site_a.id])
    return client_for(fx.users[user_key]).get(url)


@pytest.mark.parametrize("user_key", ["admin", "auditor"])
def test_history_shows_old_and_new_value_to_audit_roles(fx, client_for, request_a, site_a, user_key):  # noqa: F811
    services.save_answer(fx.users["user_a"], fx.entities["A"], rq(request_a, "E1_1"), site=site_a, value="100")
    services.save_answer(fx.users["user_a"], fx.entities["A"], rq(request_a, "E1_1"), site=site_a, value="120")
    page = _page(fx, client_for, user_key, request_a, site_a).content.decode()
    assert "History" in page and "Changed" in page and "100.000000" in page and "120.000000" in page


@pytest.mark.parametrize("user_key", ["user_a", "manager_a", "reviewer"])
def test_history_is_hidden_from_roles_without_the_audit_log(fx, client_for, request_a, site_a, user_key):  # noqa: F811
    services.save_answer(fx.users["user_a"], fx.entities["A"], rq(request_a, "E1_1"), site=site_a, value="100")
    response = _page(fx, client_for, user_key, request_a, site_a)
    assert response.status_code == 200 and 'class="panel history"' not in response.content.decode()


def test_history_only_holds_entries_of_this_page(fx, client_for, request_a, site_a):  # noqa: F811
    services.save_answer(fx.users["user_a"], fx.entities["A"], rq(request_a, "E1_1"), site=site_a, value="100")
    site_b = services.add_site(fx.users["user_b"], fx.entities["B"], "Plant B1", "production", "NL")
    services.save_answer(fx.users["user_b"], fx.entities["B"], rq(request_a, "E1_1"), site=site_b, value="777")
    page = _page(fx, client_for, "admin", request_a, site_a).content.decode()
    assert "100.000000" in page and "777" not in page


def test_audit_log_export_is_csv_and_is_itself_logged(fx, client_for, request_a):  # noqa: F811
    group = fx.groups["northwind"]
    response = client_for(fx.users["auditor"]).get(reverse("audit:audit_export", args=[group.id]))
    assert response.status_code == 200 and response["Content-Type"].startswith("text/csv")
    body = response.content.decode("utf-8")
    assert body.startswith("﻿When;Who;Action;Object") and "Created" in body
    assert AuditLogEntry.objects.filter(action="export", new_value__export="audit_log").exists()


@pytest.mark.parametrize("user_key", ["user_a", "manager_a", "reviewer"])
def test_audit_log_export_is_refused_without_the_right(fx, client_for, user_key):
    response = client_for(fx.users[user_key]).get(reverse("audit:audit_export", args=[fx.groups["northwind"].id]))
    assert response.status_code == 403


def test_audit_log_export_of_another_group_is_refused(fx, client_for):
    response = client_for(fx.users["admin"]).get(reverse("audit:audit_export", args=[fx.groups["othergroup"].id]))
    assert response.status_code in (403, 404)


def test_no_inline_styles_in_templates():
    offenders = [str(p.relative_to(TEMPLATES)) for p in TEMPLATES.rglob("*.html") if 'style="' in p.read_text()]
    assert offenders == []
