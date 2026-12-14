"""Step 53: the group admin may fill in entity data, the Explanation column, drilldown and the scope 2 explanation
(tasks/step-53-admin-input-explanation-drilldown.md)."""

import pytest
from django.urls import reverse

from access.policy import AccessDenied, Action, decide
from audit.models import AuditLogEntry
from core.texts import t
from datarequests import services as dr_services
from datarequests.models import Answer
from facts import services as facts_services
from submissions.models import EntitySubmission, SubmissionStatus
from tests.test_calculations import (  # noqa: F401 (shared scenario fixtures)
    answered,
    period,
    request_,
    run,
)
from tests.test_grid import _e1_answer, _row_key, _url


def _last_log(answer):
    return AuditLogEntry.objects.filter(object_type="datarequests.Answer", object_id=str(answer.pk)).order_by("-id").first()


def test_group_admin_fills_in_and_the_audit_trail_says_so(fx, client_for, answered):  # noqa: F811
    admin = client_for(fx.users["admin"])
    page = admin.get(_url(fx)).content.decode()
    assert t("grid.admin_fills_in") in page and t("grid.read_only") not in page
    answer = _e1_answer(fx)
    response = admin.post(_url(fx), {f"v-{_row_key(answer)}": "500", "action": "save"})
    assert response.status_code == 302
    answer.refresh_from_db()
    assert answer.value == 500 and answer.entered_by == fx.users["admin"]
    assert _last_log(answer).reason == t("audit.entered_by_group_admin")


def test_entity_people_change_data_without_the_admin_note(fx, client_for, answered):  # noqa: F811
    answer = _e1_answer(fx)
    client_for(fx.users["user_a"]).post(_url(fx), {f"v-{_row_key(answer)}": "501", "action": "save"})
    assert _last_log(answer).reason == ""
    assert t("grid.admin_fills_in") not in client_for(fx.users["user_a"]).get(_url(fx)).content.decode()


def test_group_admin_does_not_submit_and_is_locked_out_after_submission(fx, client_for, answered):  # noqa: F811
    a = fx.entities["A"]
    assert not decide(fx.users["admin"], Action.SUBMIT_ENTITY, a) and not decide(fx.users["admin"], Action.SUBMIT_SCOPE3, a)
    assert decide(fx.users["admin"], Action.EDIT_SCOPE3, a)
    EntitySubmission.objects.create(entity=a, theme="E1", period=answered.period, status=SubmissionStatus.SUBMITTED)
    answer = _e1_answer(fx)
    assert client_for(fx.users["admin"]).post(_url(fx), {f"v-{_row_key(answer)}": "1", "action": "save"}).status_code == 403
    answer.refresh_from_db()
    assert answer.value != 1


@pytest.mark.parametrize("role", ["reviewer", "auditor", "other_admin", "user_b", "manager_b"])
def test_other_roles_still_cannot_fill_in_for_entity_a(fx, answered, role):  # noqa: F811
    answer = _e1_answer(fx)
    with pytest.raises(AccessDenied):
        dr_services.save_answer(fx.users[role], fx.entities["A"], answer.requested_question, site=answer.site, value="2")


def test_explanation_column_shows_in_the_grid_and_goes_to_the_export(fx, client_for, answered):  # noqa: F811
    page = client_for(fx.users["user_a"]).get(_url(fx)).content.decode()
    assert t("grid.col.explanation") in page and f'id="row-{_row_key(_e1_answer(fx))}"' in page
    answer = _e1_answer(fx)
    client_for(fx.users["user_a"]).post(_url(fx), {f"r-{_row_key(answer)}": "Meter read on 31 Dec.", "action": "save"})
    answer.refresh_from_db()
    assert answer.reason == "Meter read on 31 Dec."
    facts = list(facts_services._answer_facts(answered.period, [fx.entities["A"]], fx.groups["northwind"]))
    assert any(f.line == f"ANS-{answer.id}" and f.text.endswith("Meter read on 31 Dec.") for f in facts)


def test_entity_results_show_the_explanation_link_to_the_input_and_filter_by_scope(fx, client_for, answered):  # noqa: F811
    answer = _e1_answer(fx)
    client_for(fx.users["user_a"]).post(_url(fx), {f"r-{_row_key(answer)}": "Meter read on 31 Dec.", "action": "save"})
    from calculations import services as calc

    calc.run_calculation(fx.users["admin"], fx.groups["northwind"])
    url = reverse("calculations:entity", args=[fx.entities["A"].id])
    page = client_for(fx.users["admin"]).get(url).content.decode()
    assert "Meter read on 31 Dec." in page and f"#row-{_row_key(answer)}" in page and t("calc.go_to_input") in page
    scope1_only = client_for(fx.users["admin"]).get(url + "?scope=1").content.decode()
    assert "Meter read on 31 Dec." not in scope1_only  # E1_1 is electricity: scope 2


def test_group_page_explains_location_and_market_based_and_links_numbers(fx, client_for, run):  # noqa: F811
    page = client_for(fx.users["admin"]).get(reverse("calculations:overview", args=[fx.groups["northwind"].id])).content.decode()
    assert t("calc.explain.title") in page and t("calc.explain.both") in page
    assert f'{reverse("calculations:entity", args=[fx.entities["A"].id])}?scope=2#lines' in page


def test_entity_user_cannot_drill_into_another_entity(fx, client_for, run):  # noqa: F811
    response = client_for(fx.users["user_a"]).get(reverse("calculations:entity", args=[fx.entities["B"].id]) + "?scope=1")
    assert response.status_code == 403


def test_answer_model_is_unchanged_for_the_explanation(db):
    """The Explanation column uses the existing field (no migration): it is required for estimated and not applicable."""
    assert Answer._meta.get_field("reason").blank
