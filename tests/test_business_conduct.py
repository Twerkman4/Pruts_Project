"""G1 Business conduct (steps 28a and 28b, plan "Plan G1 Business conduct", SPEC 5.10). The group fills in the texts, three
yes/no datapoints and a list of supplier categories; G1 has no phase-in for the group (other undertakings, ESRS 1
paragraph 127)."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from django.urls import reverse

from access.policy import AccessDenied
from calculations import business_conduct as bc
from datarequests import services as dr
from datarequests.models import QuestionCatalogue
from audit.models import AuditAction, AuditLogEntry
from disclosures import services, structure
from esrs import services as esrs
from esrs.catalogue import load, where_in_tool
from facts import dimensions as dim
from facts import mapping
from facts import services as facts
from tests.test_datarequests import DEADLINE, approved_dma, media  # noqa: F401 (fixture)

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "step28b_business_conduct.json").read_text(encoding="utf-8"))
EXPECTED = FIXTURE["expected"]
KEYS = ["G1_1", "G1_2", "G1_3", "G1_4", "G1_5"]
ALL_SUB_TOPICS = ("E1.1", "G1.1", "G1.2", "G1.3")
YES_NO = {"ESRS26_G1-1_01", "ESRS26_G1-1_02", "ESRS26_G1-2_03"}


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def material(fx, period):
    return approved_dma(fx, period, ALL_SUB_TOPICS)


@pytest.fixture
def section(fx, group, period, material):
    return services.start_section(fx.users["admin"], group, period, "G1")


def _ids():
    return {d["id"] for d in load().datapoints if d["topic"] == "G1"}


def _asks():
    return [a for r in structure.narrative_for("G1").values() for a in r.asks]


def _category(fx, section, name="Raw materials", standard="30", sme="", actor="admin", category=None):
    return services.save_supplier_category(fx.users[actor], section, name, standard, sme, category=category)


# Step 28a: the group page ------------------------------------------------------------------------------------------

def test_every_datapoint_has_a_place(db):
    assert "G1" in structure.TOPICS
    asked = {a.datapoint_id for a in _asks()}
    elsewhere = set(structure.G1_ENTITY_DATAPOINTS) | set(structure.G1_SUPPLIER_CATEGORY_DATAPOINTS)
    gdr = {i for i in _ids() if ".GDR-" in i}
    assert asked | elsewhere | gdr == _ids() and not asked & elsewhere
    assert all(where_in_tool(i) for i in asked | gdr | set(structure.G1_SUPPLIER_CATEGORY_DATAPOINTS))


def test_kinds_optional_and_sub_topics(db):
    conditional = {d["id"] for d in load().datapoints if d["topic"] == "G1" and d["conditional"]}
    for ask in _asks():
        assert ask.optional == (ask.datapoint_id in conditional)
        assert (ask.kind == structure.YES_NO) == (ask.datapoint_id in YES_NO)
        assert ask.sub_topics == structure.G1_SUB_TOPICS[ask.datapoint_id]
    assert {a.datapoint_id for a in _asks() if a.optional} == {"ESRS26_G1-2_02"}


def test_g1_has_no_phase_in_for_other_undertakings(db):
    """ESRS 1 paragraph 127 does not name G1: no datapoint has a phase-in in the column of other undertakings."""
    assert all("other_undertakings" not in d["phase_in"] for d in load().datapoints if d["topic"] == "G1")
    assert "G1" not in esrs.WHOLE_TOPIC_PHASE_IN


def test_g1_cannot_be_left_out_as_a_whole(fx, period, material):
    with pytest.raises(esrs.EsrsError, match="phase_in.error.no_topic_phase_in"):
        esrs.set_topic_omitted(fx.users["admin"], period, "G1", True, "First year.")


def test_not_before_the_topic_is_material(fx, group, period):
    approved_dma(fx, period, ("E1.1",))
    with pytest.raises(services.DisclosureError, match="disclosures.error.not_material"):
        services.start_section(fx.users["admin"], group, period, "G1")


def test_approval_needs_the_asks_of_material_sub_topics_only(fx, group, period):
    approved_dma(fx, period, ("E1.1", "G1.2"))
    section = services.start_section(fx.users["admin"], group, period, "G1")
    problems = services.problems(section)
    open_ids = {label for key, label in problems if key == "disclosures.problem.datapoint_open"}
    assert open_ids == {"ESRS26_G1-5_02", "ESRS26_G1-5_03"}
    assert "disclosures.problem.no_supplier_categories" not in [k for k, _ in problems]


def test_approval_needs_all_required_asks_when_all_sub_topics_are_material(fx, section):
    open_ids = {label for key, label in services.problems(section) if key == "disclosures.problem.datapoint_open"}
    assert open_ids == {a.datapoint_id for a in _asks() if not a.optional}
    assert "disclosures.problem.no_supplier_categories" in [k for k, _ in services.problems(section)]
    with pytest.raises(services.DisclosureError, match="disclosures.error.incomplete"):
        services.approve(fx.users["admin"], section)


def test_approve_with_everything_given(fx, section):
    admin = fx.users["admin"]
    for ask in _asks():
        if ask.datapoint_id == "ESRS26_G1-5_03":
            services.save_answer(admin, section, ask.datapoint_id, not_applicable=True, reason="No such appointments in 2026.")
        else:
            services.save_answer(admin, section, ask.datapoint_id, text="yes" if ask.kind == structure.YES_NO else "Text.")
    _category(fx, section)
    for kind in ("policies", "actions", "targets"):
        services.set_no_items_reason(admin, section, kind, "Not adopted yet.")
    assert services.problems(section) == []
    services.approve(admin, section)
    record = services.content(section)
    assert record["supplier_categories"][0]["name"] == "Raw materials"
    with pytest.raises(AccessDenied):  # locked after approval
        _category(fx, section, name="Services", standard="14")


def test_supplier_categories_are_logged(fx, section):
    category = _category(fx, section, sme="20")
    _category(fx, section, name="Raw materials", standard="45", sme="", category=category)
    entries = list(AuditLogEntry.objects.filter(object_type="disclosures.SupplierCategory").order_by("id"))
    assert [e.action for e in entries] == [AuditAction.CREATE, AuditAction.UPDATE]
    assert entries[-1].old_value == {"name": "Raw materials", "standard_days": 30, "sme_days": 20}
    assert entries[-1].new_value == {"name": "Raw materials", "standard_days": 45, "sme_days": None}
    services.delete_supplier_category(fx.users["admin"], section, category)
    assert AuditLogEntry.objects.filter(object_type="disclosures.SupplierCategory", action=AuditAction.DELETE).count() == 1


@pytest.mark.parametrize("role", ["reviewer", "auditor", "manager_a", "user_a"])
def test_only_the_group_admin_changes_the_list(fx, section, role):
    with pytest.raises(AccessDenied):
        _category(fx, section, actor=role)


@pytest.mark.parametrize("name, standard, sme, error", [
    ("", "30", "", "supplier_category_name"),
    ("Services", "", "", "supplier_category_days"),
    ("Services", "-1", "", "supplier_category_days"),
    ("Services", "30.5", "", "supplier_category_days"),
    ("Services", "366", "", "supplier_category_days"),
    ("Services", "30", "thirty", "supplier_category_days"),
])
def test_wrong_values_are_refused(fx, section, name, standard, sme, error):
    with pytest.raises(services.DisclosureError, match=error):
        _category(fx, section, name=name, standard=standard, sme=sme)


def test_names_are_unique_and_list_is_only_for_g1(fx, group, period, section):
    _category(fx, section)
    with pytest.raises(services.DisclosureError, match="supplier_category_exists"):
        _category(fx, section, name="RAW materials")
    e1 = services.start_section(fx.users["admin"], group, period, "E1")
    with pytest.raises(services.DisclosureError, match="disclosures.error.invalid"):
        _category(fx, e1)


def test_facts_per_supplier_category(fx, group, period, section):
    _category(fx, section, sme="20")
    _category(fx, section, name="Services", standard="14")
    rows = [f for f in facts.facts(fx.users["admin"], group, period) if f.datapoint in ("ESRS26_G1-6_02", "ESRS26_G1-6_03")]
    by = {(f.datapoint, f.ud["ud8"]): f.amount for f in rows}
    assert by == {("ESRS26_G1-6_02", "Raw materials"): Decimal(30), ("ESRS26_G1-6_03", "Raw materials"): Decimal(20),
                  ("ESRS26_G1-6_02", "Services"): Decimal(14)}
    assert all(f.unit == "days" for f in rows)
    assert not [f for f in facts.facts(fx.users["user_a"], group, period, entity=fx.entities["A"]) if f.datapoint == "ESRS26_G1-6_02"]


def test_group_page_and_access(fx, client_for, group, period, section):
    url = reverse("disclosures:narrative", args=[group.id, "G1", period.id, "G1-1"])
    admin = client_for(fx.users["admin"])
    assert admin.get(url).status_code == 200
    assert admin.post(url, {"ESRS26_G1-1_01____value": "yes"}).status_code == 302
    assert section.answers.filter(datapoint_id="ESRS26_G1-1_01", text="yes").exists()
    overview = admin.get(reverse("disclosures:overview", args=[group.id, "G1"]) + f"?period={period.id}").content.decode()
    assert "Supplier categories and payment terms" in overview
    assert client_for(fx.users["user_a"]).get(url).status_code == 403
    assert client_for(fx.users["other_admin"]).get(url).status_code in (403, 404)


def test_supplier_category_page_and_access(fx, client_for, group, period, section):
    url = reverse("disclosures:supplier_categories", args=[group.id, "G1", period.id])
    admin = client_for(fx.users["admin"])
    assert admin.post(url, {"name": "Logistics", "standard_days": "60", "sme_days": "30"}).status_code == 302
    page = admin.get(url).content.decode()
    assert "Logistics" in page and "60" in page
    assert client_for(fx.users["reviewer"]).get(url).status_code == 200
    assert client_for(fx.users["user_a"]).get(url).status_code == 403
    assert client_for(fx.users["user_a"]).post(url, {"name": "X", "standard_days": "1"}).status_code == 403
    assert client_for(fx.users["other_admin"]).get(url).status_code in (403, 404)
    assert admin.get(reverse("disclosures:supplier_categories", args=[group.id, "E1", period.id])).status_code == 404
    assert [c.name for c in services.supplier_categories(period)] == ["Logistics"]


def test_menu_link_when_material(fx, client_for, group, material):
    home = client_for(fx.users["admin"]).get(reverse("core:home")).content.decode()
    assert reverse("disclosures:overview", args=[group.id, "G1"]) in home


# Step 28b: questions for the entities, calculations and export --------------------------------------------------------

@pytest.fixture
def request_(fx, group, period, material):
    return dr.start_request(fx.users["admin"], group, period, DEADLINE)


@pytest.fixture
def users(fx):
    return {"A": fx.users["user_a"], "B": fx.users["user_b"]}


def _save(fx, request, users, rows):
    for a in rows:
        rq = request.requested_questions.get(question__key=a["q"])
        dr.save_answer(users[a["entity"]], fx.entities[a["entity"]], rq, kind=a.get("kind", ""), value=a["value"])


@pytest.fixture
def answers(fx, request_, users):
    _save(fx, request_, users, FIXTURE["answers"])
    return request_


def _rows(fx, request, period, keys=("A", "B")):
    return bc.entities(request, [fx.entities[k] for k in keys], period)


def _values(t_):
    return {"convictions": t_.total("convictions"), "fines": t_.fines(), "contributions": t_.contributions(),
            "within_terms": t_.within_terms(), "proceedings": t_.total("proceedings")}


def test_catalogue_v9_adds_the_questions(db):
    v8, v9 = (QuestionCatalogue.objects.get(version=v) for v in ("v8", "v9"))
    assert list(v9.questions.values_list("key", flat=True)) == list(v8.questions.values_list("key", flat=True)) + KEYS
    assert all(q.level == "entity" and not q.evidence_required for q in v9.questions.filter(key__in=KEYS))
    assert {k: v9.questions.get(key=k).sub_topic_codes for k in KEYS} == {
        "G1_1": ["G1.1"], "G1_2": ["G1.1"], "G1_3": ["G1.2"], "G1_4": ["G1.3"], "G1_5": ["G1.3"]}
    assert v9.questions.get(key="G1_3").kind_keys == bc.RECIPIENTS
    assert v9.questions.get(key="G1_4").kind_keys == [bc.ALL_INVOICES, bc.WITHIN_TERMS]
    assert dr.current_catalogue().version in ("v9", "v10", "v11", "v12", "v13", "v14")  # v10 pollution (30a), v11 substances (30b), v12 energy (57)


def test_every_datapoint_is_in_the_catalogue(db):
    catalogue = load()
    for datapoint in list(bc.DATAPOINTS.values()) + [mapping.question_datapoint(k) for k in KEYS]:
        assert catalogue.datapoint(datapoint)["topic"] == "G1"
    assert set(bc.DATAPOINTS.values()) == set(structure.G1_ENTITY_DATAPOINTS)
    assert all(where_in_tool(d) == "calc" for d in structure.G1_ENTITY_DATAPOINTS)


def test_questions_follow_the_sub_topics(fx, group, period):
    approved_dma(fx, period, ("G1.2",))
    request = dr.start_request(fx.users["admin"], group, period, DEADLINE)
    required = set(request.requested_questions.filter(is_required=True).values_list("question__key", flat=True))
    assert "G1_3" in required and not {"G1_1", "G1_2", "G1_4", "G1_5"} & required


def test_counts_are_whole_numbers(fx, request_, users):
    for key, kind in (("G1_1", ""), ("G1_4", "all_invoices"), ("G1_5", "")):
        with pytest.raises(dr.DataRequestError, match="answer.error.whole_number"):
            dr.save_answer(users["A"], fx.entities["A"], request_.requested_questions.get(question__key=key), kind=kind, value="1.5")


def test_entity_users_answer_only_their_own_entity(fx, request_, users):
    with pytest.raises(AccessDenied):
        dr.save_answer(users["A"], fx.entities["B"], request_.requested_questions.get(question__key="G1_1"), value="0")


def test_metrics_match_the_hand_calculation(fx, period, answers):
    rows = {r.entity.name: r for r in _rows(fx, answers, period)}
    for key in ("A", "B"):
        values = _values(bc.totals([rows[fx.entities[key].name]]))
        assert values == {m: Decimal(v) for m, v in EXPECTED[key].items()}, key
    total = bc.totals(rows.values())
    assert _values(total) == {m: Decimal(EXPECTED["group"][m]) for m in bc.DATAPOINTS}
    assert {x: total.contributions(x) for x in bc.RECIPIENTS} == {x: Decimal(v) for x, v in EXPECTED["group"]["recipients"].items()}
    assert {c["country"]: c["total"] for c in total.contributions_by_country()} == {
        c: Decimal(v) for c, v in EXPECTED["group"]["countries"].items()}


def test_group_adds_before_dividing(fx, period, answers):
    rows = _rows(fx, answers, period)
    average = sum(bc.totals([r]).within_terms() for r in rows) / 2
    assert bc.totals(rows).within_terms() == Decimal("85.5") != average


def test_local_currency_is_converted_to_eur(fx, period, answers):
    entity = fx.entities["B"]
    entity.local_currency = "GBP"
    entity.save()
    total = bc.totals(_rows(fx, answers, period))
    assert total.contributions() == Decimal(EXPECTED["group_gbp"]["contributions"])
    assert bc.totals(_rows(fx, answers, period, ("B",))).contributions() == Decimal(EXPECTED["group_gbp"]["contributions_b"])


def test_currency_without_rate_is_listed(fx, period, answers):
    entity = fx.entities["B"]
    entity.local_currency = "XXX"
    entity.save()
    total = bc.totals(_rows(fx, answers, period))
    assert total.errors == [(entity, "conduct.error.rate_missing")]
    assert total.contributions() == Decimal(EXPECTED["A"]["contributions"]) and total.fines() == Decimal(EXPECTED["A"]["fines"])


def test_more_within_terms_than_all_is_an_error(fx, period, answers, users):
    dr.save_answer(users["B"], fx.entities["B"], answers.requested_questions.get(question__key="G1_4"), kind="within_terms", value="1501")
    total = bc.totals(_rows(fx, answers, period))
    assert total.errors == [(fx.entities["B"], "conduct.error.within_terms_above_all")]
    assert total.within_terms() == Decimal(EXPECTED["A"]["within_terms"])


def test_partial_or_zero_invoices_are_incomplete(fx, request_, users, period):
    _save(fx, request_, users, [a for a in FIXTURE["answers"] if not (a["entity"] == "B" and a.get("kind") == "within_terms")])
    total = bc.totals(_rows(fx, request_, period))
    assert total.incomplete == [fx.entities["B"]] and total.within_terms() == Decimal(EXPECTED["A"]["within_terms"])
    zero = [{"entity": "A", "q": "G1_4", "kind": k, "value": "0"} for k in (bc.ALL_INVOICES, bc.WITHIN_TERMS)]
    _save(fx, request_, users, zero)
    total = bc.totals(_rows(fx, request_, period, ("A",)))
    assert total.within_terms() is None and total.incomplete == [fx.entities["A"]]


def test_empty_is_not_delivered(fx, request_, period):
    assert _rows(fx, request_, period) == []
    empty = bc.totals([])
    assert all(v is None for v in _values(empty).values()) and empty.contributions_by_country() == []


def test_facts_carry_the_recipient_and_calculated_values(fx, group, period, answers):
    rows = facts.facts(fx.users["admin"], group, period)
    contributions = [f for f in rows if f.datapoint == "ESRS26_G1-5_01" and f.origin == "measured"]
    assert {f.ud["ud2"] for f in contributions} == set(bc.RECIPIENTS) and all(f.unit == "EUR" for f in contributions)
    calculated = {(f.entity, f.datapoint, f.ud.get("ud2", "")): f.amount for f in rows if f.line.startswith("GCO-")}
    a = fx.entities["A"].name
    assert calculated[(a, "ESRS26_G1-6_04", "")] == Decimal("90.0")
    assert calculated[(a, "ESRS26_G1-5_01", "")] == Decimal("4000.00")
    assert calculated[(a, "ESRS26_G1-5_01", "intermediary")] == Decimal("2500.00")
    assert calculated[(a, "ESRS26_G1-4_02", "")] == Decimal("20000.00")
    for f in rows:
        for ud, member in f.ud.items():
            assert ud in dim.OPEN_MEMBERS or member in dim.MEMBERS[ud]


def test_entity_facts_have_only_their_own_data(fx, group, period, answers):
    rows = facts.facts(fx.users["user_b"], group, period, entity=fx.entities["B"])
    assert rows and {f.entity for f in rows} == {fx.entities["B"].name}
    with pytest.raises(AccessDenied):
        facts.facts(fx.users["user_b"], group, period, entity=fx.entities["A"])


def test_pages_show_the_metrics(fx, client_for, group, answers):
    admin = client_for(fx.users["admin"])
    page = admin.get(reverse("calculations:conduct_group", args=[group.id])).content.decode()
    assert "Business conduct metrics" in page and "85,5 %" in page and "4.500,00" in page and "ESRS26_G1-6_04" in page
    entity_page = admin.get(reverse("calculations:conduct_entity", args=[fx.entities["A"].id])).content.decode()
    assert "90,0 %" in entity_page and "73,3" not in entity_page


def test_entity_users_see_only_their_own_metrics(fx, client_for, group, answers):
    client = client_for(fx.users["user_a"])
    assert client.get(reverse("calculations:conduct_entity", args=[fx.entities["A"].id])).status_code == 200
    assert client.get(reverse("calculations:conduct_entity", args=[fx.entities["B"].id])).status_code == 403
    assert client.get(reverse("calculations:conduct_group", args=[group.id])).status_code == 403
    assert client_for(fx.users["other_admin"]).get(reverse("calculations:conduct_group", args=[group.id])).status_code in (403, 404)


def test_grid_and_menu_for_the_entity(fx, client_for, answers):
    from datarequests import grid

    assert "G1" in grid.topics_for(answers, fx.entities["A"])
    client = client_for(fx.users["user_a"])
    page = client.get(reverse("datarequests:topic", args=[fx.entities["A"].id, "G1"])).content.decode()
    assert "Political contributions" in page and "Elected representative or candidate" in page
    assert reverse("calculations:conduct_entity", args=[fx.entities["A"].id]) in page


def test_answers_are_logged(fx, answers):
    entries = AuditLogEntry.objects.filter(action=AuditAction.CREATE, object_type="datarequests.Answer")
    assert entries.count() >= len(FIXTURE["answers"])


def test_answers_are_locked_after_submission(fx, group, period, media):
    from submissions.services import submit_entity
    from tests.test_datarequests import answer_everything

    approved_dma(fx, period, ("G1.1", "G1.2", "G1.3"))
    request = dr.start_request(fx.users["admin"], group, period, DEADLINE)
    entity, user = fx.entities["A"], fx.users["user_a"]
    site = dr.add_site(user, entity, "Plant A1", "production", "NL")
    answer_everything(fx, request, entity, user, site)
    submit_entity(fx.users["manager_a"], entity, "G1")  # each theme is submitted on its own (step 32)
    with pytest.raises(AccessDenied):
        dr.save_answer(user, entity, request.requested_questions.get(question__key="G1_1"), value="2")
