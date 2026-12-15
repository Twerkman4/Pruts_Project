"""Input grid per topic and the Calculate preview (SPEC 5.3, tasks/step-10-topic-grid.md). Expected values come from the
hand calculation in tests/fixtures/step05_emissions.json."""

from decimal import Decimal

import pytest
from django.urls import reverse

from audit.models import AuditAction, AuditLogEntry
from calculations import services as calc
from calculations.models import CalculationRun, EmissionResult
from core import numbers
from core.texts import t
from datarequests import grid
from datarequests.models import Answer
from submissions.models import EntitySubmission, SubmissionStatus
from tests.test_calculations import FIXTURE, answered, period, request_  # noqa: F401 (shared scenario fixtures)


def _url(fx, key="A", topic="E1"):
    return reverse("datarequests:topic", args=[fx.entities[key].id, topic])


def _e1_answer(fx):
    return Answer.objects.get(entity=fx.entities["A"], requested_question__question__key="E1_1", site__name="Plant A1")


def _answer_log():
    return AuditLogEntry.objects.filter(object_type="datarequests.Answer")


def _row_key(answer):
    return f"{answer.requested_question_id}-{answer.site_id or 0}-{answer.kind or '_'}"


# Topic ---------------------------------------------------------------------------------------------------

def test_topic_comes_from_the_esrs_reference(fx, answered):
    keys = {rq.question.key: grid.topic_of(rq.question) for rq in answered.requested_questions.select_related("question")}
    assert keys["P1"] == keys["P2"] == grid.PROFILE_TOPIC
    assert {keys[k] for k in keys if k.startswith("E")} == {"E1"}
    assert grid.topics_for(answered, fx.entities["A"]) == [grid.PROFILE_TOPIC, "E1"]


def test_unknown_topic_is_not_found(fx, client_for, answered):
    assert client_for(fx.users["user_a"]).get(_url(fx, topic="S1")).status_code == 404


# Preview -------------------------------------------------------------------------------------------------

def test_preview_matches_the_hand_calculation_and_stores_nothing(fx, answered):
    for key, expected in FIXTURE["expected_totals_tonnes"].items():
        preview = calc.preview_entity(fx.users["admin"], fx.entities[key])
        for name in ["scope1", "scope2_location", "scope2_market"]:
            assert preview["summary"]["tonnes"][name] == Decimal(expected[name]), (key, name)
        assert all(line.entity_id == fx.entities[key].id for line in preview["lines"])
    assert not CalculationRun.objects.exists() and not EmissionResult.objects.exists()
    assert not AuditLogEntry.objects.filter(object_type__icontains="calculation").exists()


def test_preview_gives_the_same_lines_as_a_run(fx, answered):
    preview = calc.preview_entity(fx.users["user_a"], fx.entities["A"])
    run = calc.run_calculation(fx.users["admin"], fx.groups["northwind"])
    stored = sorted((r.answer_id, r.method, r.kg_co2e) for r in run.emissions.filter(entity=fx.entities["A"], scope__in=[1, 2]))
    assert sorted((line.answer_id, line.method, line.kg_co2e) for line in preview["lines"]) == stored


def test_preview_refused_for_another_entity(fx, answered):
    from access.policy import AccessDenied

    for role in ["user_a", "manager_a", "other_admin"]:
        with pytest.raises(AccessDenied):
            calc.preview_entity(fx.users[role], fx.entities["B"])


@pytest.mark.parametrize("role", ["user_a", "admin", "reviewer", "auditor"])
def test_calculate_on_the_grid(fx, client_for, answered, role):
    page = client_for(fx.users[role]).get(_url(fx) + "?calculate=1").content.decode()
    assert "Calculation preview" in page and "80,566" in page and "106,068" in page and "70,299" in page
    assert not CalculationRun.objects.exists()


# Grid: read and save -----------------------------------------------------------------------------------------

def test_grid_shows_all_questions_of_the_topic_with_profile_on_top(fx, client_for, answered):
    page = client_for(fx.users["user_a"]).get(_url(fx)).content.decode()
    for text in ["Profile (ESRS 2)", "Climate change (E1)", "NACE code of the site", "Electricity bought", "Plant A1", 'value="412.350"']:
        assert text in page, text
    assert page.index("Profile (ESRS 2)") < page.index("Electricity bought")
    assert "Plant B1" not in page


def test_save_changes_only_the_changed_cell_and_logs_it(fx, client_for, answered):
    answer = _e1_answer(fx)
    before = _answer_log().count()
    response = client_for(fx.users["user_a"]).post(_url(fx), {f"v-{_row_key(answer)}": "500000", f"l-{_row_key(answer)}": "measured"})
    assert response.status_code == 302
    answer.refresh_from_db()
    assert answer.value == Decimal("500000")
    entries = list(_answer_log().order_by("id")[before:])
    assert len(entries) == 1 and entries[0].action == AuditAction.UPDATE
    assert entries[0].old_value["value"] == "412350.000000" and entries[0].new_value["value"] == "500000.000000"


def test_full_post_of_unchanged_grid_changes_nothing(fx, client_for, answered):
    client = client_for(fx.users["user_a"])
    token = numbers.activate("nl")  # the page shows values in the notation of the user (default 1.234,56)
    try:
        sections = grid.build(answered, fx.entities["A"], "E1")
    finally:
        numbers.reset(token)
    data = {}
    for row in [r for s in sections for r in s.rows]:
        data.update({f"v-{row.key}": row.value, f"x-{row.key}": row.text, f"l-{row.key}": row.label, f"r-{row.key}": row.reason})
    before = _answer_log().count()
    assert client.post(_url(fx), data).status_code == 302
    assert [(e.action, e.old_value, e.new_value) for e in _answer_log().order_by("id")[before:]] == []


def test_one_wrong_cell_saves_nothing(fx, client_for, answered):
    answer = _e1_answer(fx)
    gas = Answer.objects.get(entity=fx.entities["A"], requested_question__question__key="E1_3")
    before = _answer_log().count()
    response = client_for(fx.users["user_a"]).post(
        _url(fx), {f"v-{_row_key(answer)}": "500000", f"v-{_row_key(gas)}": "abc"}
    )
    page = response.content.decode()
    assert response.status_code == 200 and "Nothing was saved" in page and "Give a number of zero or more" in page
    assert 'value="500000"' in page  # the user keeps what they typed
    answer.refresh_from_db()
    assert answer.value == Decimal("412350") and _answer_log().count() == before


def test_estimated_needs_a_reason(fx, client_for, answered):
    answer = _e1_answer(fx)
    response = client_for(fx.users["user_a"]).post(_url(fx), {f"l-{_row_key(answer)}": "estimated"})
    assert response.status_code == 200 and t("answer.error.reason_required") in response.content.decode()


def test_emptied_row_removes_the_answer(fx, client_for, answered):
    answer = _e1_answer(fx)
    client_for(fx.users["user_a"]).post(_url(fx), {f"v-{_row_key(answer)}": ""})
    assert not Answer.objects.filter(pk=answer.pk).exists()
    assert AuditLogEntry.objects.filter(action=AuditAction.DELETE, object_id=str(answer.pk)).exists()


def test_new_value_in_an_empty_kind_row(fx, client_for, answered):
    sections = grid.build(answered, fx.entities["A"], "E1")
    empty = next(r for s in sections for r in s.rows if r.answer is None and r.has_value and r.question.kinds)
    client_for(fx.users["user_a"]).post(_url(fx), {f"v-{empty.key}": "12,5", f"l-{empty.key}": "estimated", f"r-{empty.key}": "From the logbook."})
    new = Answer.objects.get(entity=fx.entities["A"], requested_question=empty.requested_question, site=empty.site, kind=empty.kind)
    assert new.value == Decimal("12.5") and new.label == "estimated"


# Rights, isolation, locking ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("role", ["user_a", "manager_a", "other_admin"])
def test_entity_a_cannot_open_or_change_the_grid_of_b(fx, client_for, answered, role):
    client = client_for(fx.users[role])
    assert client.get(_url(fx, "B")).status_code in (403, 404)
    assert client.get(_url(fx, "B") + "?calculate=1").status_code in (403, 404)
    assert client.post(_url(fx, "B"), {}).status_code in (403, 404)


@pytest.mark.parametrize("role", ["reviewer", "auditor"])
def test_group_roles_read_but_cannot_save(fx, client_for, answered, role):
    client = client_for(fx.users[role])
    page = client.get(_url(fx)).content.decode()
    assert "You can read this grid but not change it." in page and " disabled" in page
    answer = _e1_answer(fx)
    assert client.post(_url(fx), {f"v-{_row_key(answer)}": "1"}).status_code == 403
    answer.refresh_from_db()
    assert answer.value == Decimal("412350")


def test_locked_after_submission(fx, client_for, answered):
    EntitySubmission.objects.create(entity=fx.entities["A"], theme="E1", period=answered.period, status=SubmissionStatus.SUBMITTED)
    client = client_for(fx.users["user_a"])
    assert "You can read this grid but not change it." in client.get(_url(fx)).content.decode()
    answer = _e1_answer(fx)
    assert client.post(_url(fx), {f"v-{_row_key(answer)}": "1"}).status_code == 403
    answer.refresh_from_db()
    assert answer.value == Decimal("412350")
    # entity B is not locked by the submission of A
    assert "You can read this grid" not in client_for(fx.users["user_b"]).get(_url(fx, "B")).content.decode()


def test_step_bar_opens_the_grid(fx, client_for, answered):
    page = client_for(fx.users["user_a"]).get(reverse("submissions:entity_detail", args=[fx.entities["A"].id])).content.decode()
    assert f'href="{_url(fx)}"' in page


# Step 56: one block per location, None of these, formula and MWh in the preview ---------------------------------------

def test_rows_are_in_one_block_per_location_and_the_entity_rows_come_last(fx, answered):
    sections = grid.build(answered, fx.entities["A"], "E1")
    e1 = next(s for s in sections if s.topic == "E1")
    sites = [r.site.name if r.site else None for r in e1.rows]
    blocks = [name for i, name in enumerate(sites) if i == 0 or name != sites[i - 1]]
    assert len(blocks) == len(set(blocks)), "a location must not come back after another block"
    assert blocks[-1] is None and e1.grouped
    assert not next(s for s in sections if s.topic == "ESRS2").grouped  # the profile has no header rows


def test_page_has_a_header_per_location_and_none_of_these_for_questions_with_kinds(fx, client_for, answered):
    page = client_for(fx.users["user_a"]).get(_url(fx)).content.decode()
    assert 'class="group-row"' in page and "Plant A1" in page
    e1 = next(s for s in grid.build(answered, fx.entities["A"], "E1") if s.topic == "E1")
    groups = {r.none_group for r in e1.rows if r.none_group}
    assert groups and page.count("data-none=") == len(groups)
    assert page.count('data-none-group="') == sum(1 for r in e1.rows if r.none_group)
    assert "None of these" in page


def test_none_of_these_is_not_offered_when_the_theme_is_locked(fx, client_for, answered):
    assert "data-none=" in client_for(fx.users["user_a"]).get(_url(fx)).content.decode()  # open: the button is there
    EntitySubmission.objects.create(entity=fx.entities["A"], theme="E1", period=answered.period, status=SubmissionStatus.SUBMITTED)
    page = client_for(fx.users["user_a"]).get(_url(fx)).content.decode()
    assert "data-none=" not in page


def test_none_of_these_saves_nothing_by_itself_and_zero_is_an_explicit_answer(fx, client_for, answered):
    e1 = next(s for s in grid.build(answered, fx.entities["A"], "E1") if s.topic == "E1")
    empty = [r for r in e1.rows if r.none_group and r.answer is None]
    assert empty, "the fixture must have an empty kind row"
    before = Answer.objects.count()
    client_for(fx.users["user_a"]).get(_url(fx))  # opening the page and clicking the button (browser only) saves nothing
    assert Answer.objects.count() == before
    data = {f"v-{r.key}": "0" for r in empty}  # what the browser sends after the button and Save
    assert client_for(fx.users["user_a"]).post(_url(fx), data).status_code == 302
    assert Answer.objects.count() == before + len(empty)
    assert all(Answer.objects.get(entity=fx.entities["A"], requested_question=r.requested_question, site=r.site, kind=r.kind).value == 0
               for r in empty)


def test_preview_shows_the_formula_and_the_energy_in_mwh_per_row(fx, client_for, answered):
    page = client_for(fx.users["user_a"]).get(_url(fx) + "?calculate=1").content.decode()
    # Plant A1: 412,350 kWh x 0.2 kg CO2e/kWh = 82,470 kg = 82.470 t (hand calculation), in the notation 1.234,56
    assert "412.350,000 kWh × 0,2 kg CO2e/kWh = 82,470 t CO2e" in page
    assert "Energy: 412,350 MWh" in page  # 412,350 kWh / 1,000 = 412.350 MWh


def test_preview_energy_does_not_change_the_totals(fx, client_for, answered):
    page = client_for(fx.users["user_a"]).get(_url(fx) + "?calculate=1").content.decode()
    assert "80,566" in page and "106,068" in page and "70,299" in page  # same hand-calculated totals as before
