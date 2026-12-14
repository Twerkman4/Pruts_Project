"""S2, S3 and S4: topics that only the group fills in (steps 27c to 27e, plan "Plan S1 tot en met S4"). The asks come from the
official catalogue; conditional datapoints are optional. The group may leave out a whole topic because of a phase-in
(ESRS 1 paragraph 127 (a)). No questions for entities."""

import pytest
from django.urls import reverse

from access.policy import AccessDenied
from datarequests import services as dr
from disclosures import services, structure
from esrs import services as esrs
from esrs.catalogue import load, where_in_tool
from tests.test_datarequests import DEADLINE, approved_dma

TOPICS = {"S2": "S2.1", "S3": "S3.1", "S4": "S4.1"}  # topic -> one of its sub-topics
YES_NO = {"S2": {"ESRS26_S2-1_02", "ESRS26_S2-1_03", "ESRS26_S2-2_05"}, "S3": {"ESRS26_S3-2_06"}, "S4": {"ESRS26_S4-2_04"}}


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def material(fx, period):
    dma = approved_dma(fx, period, ("E1.1",) + tuple(TOPICS.values()))
    esrs.set_group_column(fx.users["admin"], period, "other_undertakings")  # the group's phase-in column (step 29)
    return dma


def _section(fx, group, period, topic):
    return services.start_section(fx.users["admin"], group, period, topic)


def _ids(topic):
    return {d["id"] for d in load().datapoints if d["topic"] == topic}


@pytest.mark.parametrize("topic", TOPICS)
def test_every_datapoint_of_the_topic_has_a_place(db, topic):
    assert topic in structure.TOPICS
    asked = {a.datapoint_id for r in structure.narrative_for(topic).values() for a in r.asks}
    assert asked == {i for i in _ids(topic) if ".GDR-" not in i}
    assert all(where_in_tool(i) == "disclosures" for i in _ids(topic))


@pytest.mark.parametrize("topic", TOPICS)
def test_conditional_datapoints_are_optional_and_yes_no_kinds(db, topic):
    conditional = {d["id"] for d in load().datapoints if d["topic"] == topic and d["conditional"]}
    for requirement in structure.narrative_for(topic).values():
        for ask in requirement.asks:
            assert ask.optional == (ask.datapoint_id in conditional)
            assert (ask.kind == structure.YES_NO) == (ask.datapoint_id in YES_NO[topic])


@pytest.mark.parametrize("topic", TOPICS)
def test_no_questions_for_entities(fx, group, period, material, topic):
    request = dr.start_request(fx.users["admin"], group, period, DEADLINE)
    keys = request.requested_questions.values_list("question__key", flat=True)
    assert not any(k.startswith(topic + "_") for k in keys)


@pytest.mark.parametrize("topic", TOPICS)
def test_not_before_the_topic_is_material(fx, group, period, topic):
    approved_dma(fx, period, ("E1.1",))
    with pytest.raises(services.DisclosureError, match="disclosures.error.not_material"):
        _section(fx, group, period, topic)


@pytest.mark.parametrize("topic", TOPICS)
def test_approval_needs_the_required_datapoints(fx, group, period, material, topic):
    section = _section(fx, group, period, topic)
    open_ids = {label for key, label in services.problems(section) if key == "disclosures.problem.datapoint_open"}
    required = {a.datapoint_id for r in structure.narrative_for(topic).values() for a in r.asks if not a.optional}
    assert {i.split(" ")[0] for i in open_ids} == required
    with pytest.raises(services.DisclosureError, match="disclosures.error.incomplete"):
        services.approve(fx.users["admin"], section)


@pytest.mark.parametrize("topic", TOPICS)
def test_whole_topic_left_out_by_phase_in(fx, group, period, material, topic):
    section = _section(fx, group, period, topic)
    with pytest.raises(esrs.EsrsError, match="phase_in.error.reason_required"):
        esrs.set_topic_omitted(fx.users["admin"], period, topic, True)
    choices = esrs.set_topic_omitted(fx.users["admin"], period, topic, True, "First two years of reporting (ESRS 1 par. 127 a).")
    assert len(choices) == len(_ids(topic)) and esrs.topic_fully_omitted(period, topic)
    assert services.problems(section) == []
    services.approve(fx.users["admin"], section)
    with pytest.raises(esrs.EsrsError, match="phase_in.error.topic_approved"):
        esrs.set_topic_omitted(fx.users["admin"], period, topic, False)


@pytest.mark.parametrize("topic", TOPICS)
def test_report_the_topic_again(fx, group, period, material, topic):
    esrs.set_topic_omitted(fx.users["admin"], period, topic, True, "First year.")
    esrs.set_topic_omitted(fx.users["admin"], period, topic, False)
    assert esrs.omitted_ids(period) & _ids(topic) == set()


@pytest.mark.parametrize("topic", TOPICS)
def test_only_the_group_admin_leaves_a_topic_out(fx, period, material, topic):
    for user in ("reviewer", "user_a"):
        with pytest.raises(AccessDenied):
            esrs.set_topic_omitted(fx.users[user], period, topic, True, "First year.")


def test_topic_without_phase_in_cannot_be_left_out(fx, period, material):
    with pytest.raises(esrs.EsrsError, match="phase_in.error.no_topic_phase_in"):
        esrs.set_topic_omitted(fx.users["admin"], period, "E1", True, "Reason.")


@pytest.mark.parametrize("topic", TOPICS)
def test_phase_in_button_on_the_topic_page(fx, client_for, group, period, material, topic):
    admin = client_for(fx.users["admin"])
    page = admin.get(reverse("esrs:topic", args=[group.id, topic])).content.decode()
    assert "Leave out the topic" in page
    url = reverse("esrs:phase_in_topic", args=[group.id, topic])
    assert admin.post(url, {"omitted": "1", "reason": "First year."}).status_code == 302
    assert esrs.topic_fully_omitted(period, topic)
    assert client_for(fx.users["user_a"]).post(url, {"omitted": "0"}).status_code == 403
    assert esrs.topic_fully_omitted(period, topic)


@pytest.mark.parametrize("topic", TOPICS)
def test_group_page_and_access(fx, client_for, group, period, material, topic):
    section = _section(fx, group, period, topic)
    code = next(iter(structure.narrative_for(topic)))
    url = reverse("disclosures:narrative", args=[group.id, topic, period.id, code])
    admin = client_for(fx.users["admin"])
    assert admin.get(url).status_code == 200
    assert admin.get(reverse("disclosures:overview", args=[group.id, topic])).status_code == 200
    assert client_for(fx.users["user_a"]).get(url).status_code == 403
    assert client_for(fx.users["other_admin"]).get(url).status_code in (403, 404)
    ask = structure.narrative_for(topic)[code].asks[0]
    field = f"{ask.datapoint_id}__{ask.parts[0] if ask.parts else ''}__value"
    assert admin.post(url, {field: "yes" if ask.kind == structure.YES_NO else "Our policy covers all workers."}).status_code == 302
    assert section.answers.filter(datapoint_id=ask.datapoint_id).exists()


@pytest.mark.parametrize("topic", TOPICS)
def test_menu_link_when_material(fx, client_for, group, material, topic):
    home = client_for(fx.users["admin"]).get(reverse("core:home")).content.decode()
    assert reverse("disclosures:overview", args=[group.id, topic]) in home


@pytest.mark.parametrize("topic", TOPICS)
def test_changes_are_logged(fx, group, period, material, topic):
    from audit.models import AuditLogEntry

    section = _section(fx, group, period, topic)
    first = next(a for r in structure.narrative_for(topic).values() for a in r.asks if a.kind == structure.TEXT)
    services.save_answer(fx.users["admin"], section, first.datapoint_id, text="Text.")
    assert AuditLogEntry.objects.filter(object_type="disclosures.NarrativeAnswer").exists()
    esrs.set_topic_omitted(fx.users["admin"], period, topic, True, "First year.")
    assert AuditLogEntry.objects.filter(object_type="esrs.PhaseInChoice").count() == len(_ids(topic))
