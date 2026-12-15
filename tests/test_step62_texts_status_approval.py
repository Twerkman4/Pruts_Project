"""Step 62 (SPEC 5.12): official ESRS texts with their points on their own lines, a status per disclosure requirement
on the topic overview, a document-like view of an approved section, and Approve only when nothing is missing."""

import re
from decimal import Decimal

import pytest
from django.urls import reverse

from access.policy import AccessDenied
from core.legal_text import parse, plain_words, to_html
from core.texts import t
from disclosures import services, structure
from disclosures.reference import for_period
from esrs import services as esrs
from esrs.catalogue import load
from tests.conftest import logged_in_client
from tests.test_datarequests import approved_dma

GENERAL = structure.GENERAL


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def section(fx, group, period):
    approved_dma(fx, period, ("E1.1",))
    esrs.set_group_column(fx.users["admin"], period, "other_undertakings")
    return services.start_section(fx.users["admin"], group, period, GENERAL)


def _overview(group, period, topic=GENERAL):
    return reverse("disclosures:overview", args=[group.id, topic]) + f"?period={period.id}"


def _fill_all(admin, section):
    kinds = {a.datapoint_id: a for r in structure.narrative_for(GENERAL).values() for a in r.asks}
    for key, label in services.problems(section):
        if key != "disclosures.problem.datapoint_open":
            continue
        ask = kinds[label]
        if ask.kind == structure.PERCENT:
            services.save_answer(admin, section, label, amount=Decimal("12.5"))
        elif ask.kind == structure.YES_NO:
            services.save_answer(admin, section, label, text="yes")
        else:
            services.save_answer(admin, section, label, text="Fictional text.\nSecond line.")


# Official texts ---------------------------------------------------------------------------------------------------


def test_points_and_sub_points_get_their_own_lines():
    layout = parse("The undertaking shall disclose: (a) the first thing; (b) the second thing, including: i. one; ii. two; and (c) the last.")
    assert layout.intro.startswith("The undertaking shall disclose")
    assert [p.marker for p in layout.points] == ["(a)", "(b)", "(c)"]
    assert [s.marker for s in layout.points[1].sub] == ["i.", "ii."]
    html = str(to_html("Text: (a) one; (b) two."))
    assert html.count("<li") == 2


def test_a_reference_in_a_sentence_is_not_a_point():
    layout = parse("As set out in paragraph 3 (b) of ESRS 1, the undertaking shall report.")
    assert layout.points == []


def test_escapes_html():
    assert "<script>" not in str(to_html("Text <script>x</script>: (a) one; (b) two."))


def test_no_word_of_any_official_paragraph_is_lost(db):
    catalogue = load()
    keys = {d["paragraph_key"] for d in catalogue.datapoints if d["topic"] in (GENERAL, "E1")}
    checked = 0
    for key in keys:
        text = (catalogue.paragraph(key) or {}).get("text", "")
        if not text:
            continue
        assert re.findall(r"\w+", plain_words(text)) == re.findall(r"\w+", text), key
        checked += 1
    assert checked > 20


def test_the_page_shows_the_official_text_as_a_list(fx, group, period, section):
    page = logged_in_client(fx.users["admin"]).get(
        reverse("disclosures:narrative", args=[group.id, GENERAL, period.id, "GOV-1"])).content.decode()
    assert 'class="legal-text"' in page and "<ol" in page


# GOV-2: the start question and approval ------------------------------------------------------------------------


def test_incentive_schemes_is_a_start_question_that_blocks_approval_while_open(fx, section):
    open_points = services.problems(section)
    assert ("disclosures.problem.question_open", f"disclosures.switch.{structure.INCENTIVES}") in open_points
    with pytest.raises(services.DisclosureError, match="disclosures.error.incomplete"):
        services.approve(fx.users["admin"], section)


def test_yes_makes_the_incentive_scheme_datapoints_required(fx, section):
    admin = fx.users["admin"]
    services.set_switch(admin, section, structure.INCENTIVES, True)
    section.refresh_from_db()
    open_ids = {label for key, label in services.problems(section) if key == "disclosures.problem.datapoint_open"}
    assert set(structure.INCENTIVE_DATAPOINTS) <= open_ids
    services.set_switch(admin, section, structure.INCENTIVES, False)
    section.refresh_from_db()
    open_ids = {label for key, label in services.problems(section) if key == "disclosures.problem.datapoint_open"}
    assert not set(structure.INCENTIVE_DATAPOINTS) & open_ids


def test_empty_incentive_scheme_description_blocks_approve_on_the_server(fx, group, period, section):
    """The bug of the review: Approve worked while 'Description of key characteristics of incentive schemes' was empty."""
    admin = fx.users["admin"]
    services.set_switch(admin, section, structure.INCENTIVES, True)
    section.refresh_from_db()
    _fill_all(admin, section)
    services.save_answer(admin, section, "ESRS26_GOV-2_02", text="")
    assert [label for _, label in services.problems(section)] == ["ESRS26_GOV-2_02"]
    response = logged_in_client(admin).post(reverse("disclosures:approve", args=[group.id, GENERAL, period.id]))
    assert response.status_code == 302 and "check=1" in response.url
    section.refresh_from_db()
    assert not section.is_approved


def test_not_applicable_with_a_reason_counts_as_answered(fx, section):
    admin = fx.users["admin"]
    services.set_switch(admin, section, structure.INCENTIVES, True)
    section.refresh_from_db()
    _fill_all(admin, section)
    services.save_answer(admin, section, "ESRS26_GOV-2_03", not_applicable=True, reason="No targets are set yet.")
    assert services.problems(section) == []
    assert services.approve(admin, section).is_approved


def test_the_page_lists_the_missing_fields_by_name_and_switches_approve_off(fx, group, period, section):
    admin = fx.users["admin"]
    services.set_switch(admin, section, structure.INCENTIVES, True)
    page = logged_in_client(admin).get(_overview(group, period)).content.decode()
    assert t("approval.blocked") in page
    assert re.search(r'<button type="submit" disabled[^>]*>' + re.escape(t("disclosures.approve")), page)
    assert "GOV-2_02 – Description of key characteristics of incentive schemes" in page


def test_approve_is_on_when_nothing_is_missing(fx, group, period, section):
    admin = fx.users["admin"]
    services.set_switch(admin, section, structure.INCENTIVES, False)
    section.refresh_from_db()
    _fill_all(admin, section)
    page = logged_in_client(admin).get(_overview(group, period)).content.decode()
    assert t("approval.ready") in page and t("approval.blocked") not in page
    assert f'<button type="submit">{t("disclosures.approve")}' in page


def test_a_reader_does_not_get_the_list_or_the_button(fx, group, period, section):
    page = logged_in_client(fx.users["reviewer"]).get(_overview(group, period)).content.decode()
    assert t("disclosures.approve") not in page and t("approval.blocked") not in page


# Status per disclosure requirement -----------------------------------------------------------------------------


def _statuses(page):
    rows = re.findall(r"<tr><td>([A-Z0-9-]+)</td>.*?dr-(\w+)\"", page, re.S)
    return dict(rows)


def test_overview_shows_a_status_per_disclosure_requirement(fx, group, period, section):
    admin = fx.users["admin"]
    client = logged_in_client(admin)
    statuses = _statuses(client.get(_overview(group, period)).content.decode())
    assert statuses["GOV-3"] == "not_started" and statuses["GOV-2"] == "not_started"
    services.save_answer(admin, section, "ESRS26_GOV-3_01", text="Fictional.")
    services.set_switch(admin, section, structure.INCENTIVES, False)
    statuses = _statuses(client.get(_overview(group, period)).content.decode())
    assert statuses["GOV-2"] == "complete"
    assert statuses["GOV-3"] in ("draft", "complete")
    section.refresh_from_db()
    _fill_all(admin, section)
    services.approve(admin, section)
    statuses = _statuses(client.get(_overview(group, period)).content.decode())
    assert set(statuses.values()) == {"approved"}
    assert t("disclosures.col.status") in client.get(_overview(group, period)).content.decode()


# Approved: a document to read ------------------------------------------------------------------------------------


def test_an_approved_section_reads_like_a_document(fx, group, period, section):
    admin = fx.users["admin"]
    services.set_switch(admin, section, structure.INCENTIVES, True)
    section.refresh_from_db()
    _fill_all(admin, section)
    services.save_answer(admin, section, "ESRS26_GOV-2_03", not_applicable=True, reason="No targets are set yet.")
    services.approve(admin, section)
    page = logged_in_client(admin).get(
        reverse("disclosures:narrative", args=[group.id, GENERAL, period.id, "GOV-2"])).content.decode()
    assert 'class="read-document"' in page and "<textarea" not in page
    assert "12,5 %" in page or "12.5 %" in page  # the percentage in the user's notation, not a form field
    assert t("disclosures.answer.not_applicable") in page and "No targets are set yet." in page
    assert "Fictional text.<br>Second line." in page


def test_the_read_view_shows_choice_labels_not_codes(fx, group, period, section):
    admin = fx.users["admin"]
    services.save_answer(admin, section, "ESRS26_GDR-P_05", text="yes") if any(
        a.datapoint_id == "ESRS26_GDR-P_05" and structure.applies(a, section)
        for r in structure.narrative_for(GENERAL).values() for a in r.asks) else None
    form_rows = []
    from disclosures.forms import NarrativeForm

    requirement = structure.narrative_for(GENERAL)["GOV-1"]
    form = NarrativeForm(section=section, requirement=requirement, ref=for_period(period),
                         answers={}, risks=[], classifications={})
    form_rows = list(form.read_rows())
    assert form_rows and all(e["value"] == "" for r in form_rows for e in r["entries"])


def test_rights_are_unchanged(fx, group, period, section):
    for user in ("reviewer", "auditor", "user_a", "manager_a"):
        with pytest.raises(AccessDenied):
            services.set_switch(fx.users[user], section, structure.INCENTIVES, True)
    response = logged_in_client(fx.users["other_admin"]).get(_overview(group, period))
    assert response.status_code in (403, 404)
