"""Fact layer and CSV export (SPEC 5.7, tasks/step-16-facts-export.md). Expected totals come from the hand calculations
in tests/fixtures/step05_emissions.json and step14_energy_mix.json."""

import csv
import io
import json
from decimal import Decimal
from pathlib import Path

import pytest
from django.urls import reverse

from access.policy import AccessDenied
from audit.models import AuditAction, AuditLogEntry
from core import numbers
from esrs import catalogue
from facts import dimensions as dim
from facts import export, mapping, services
from tests.test_calculations import FIXTURE, answered, period, request_, run  # noqa: F401 (shared scenario)

MIX = json.loads((Path(__file__).parent / "fixtures" / "step14_energy_mix.json").read_text(encoding="utf-8"))


def test_every_mapped_datapoint_is_in_the_official_catalogue():
    ids = {d["id"] for d in catalogue.load().datapoints}
    assert mapping.all_datapoints() <= ids


def test_every_question_with_a_value_has_a_datapoint(db):
    from datarequests.models import AnswerType
    from datarequests.services import current_catalogue

    for q in current_catalogue().questions.filter(answer_type=AnswerType.NUMBER).exclude(key__in=mapping.NO_OWN_FACT):
        for kind in q.kind_keys or [""]:
            assert mapping.question_datapoint(q.key, kind), (q.key, kind)


@pytest.mark.parametrize("datapoint, expected", [
    ("ESRS26_E1-7_04", "ESRS E1 §26(c)"), ("ESRS26_E1-8_01", "ESRS E1 §30(a)(i)"), ("ESRS26_E1-7_01", "ESRS E1 §26"),
])
def test_reference_names_the_paragraph(datapoint, expected):
    assert services.reference(datapoint).startswith(expected)


def test_layout_has_8_fixed_and_8_user_defined_dimensions():
    assert len(dim.FIXED) == 8 and dim.USER_DEFINED == [f"ud{n}" for n in range(1, 9)]


@pytest.fixture
def group_facts(fx, run):  # noqa: F811
    return services.facts(fx.users["admin"], fx.groups["northwind"], run.period)


def test_facts_use_only_known_members_and_have_unique_lines(group_facts):
    assert group_facts
    for f in group_facts:
        assert f.origin in dim.ORIGINS and f.unit and f.scenario == dim.SCENARIO_ACTUAL, f
        for ud, member in f.ud.items():
            assert ud in dim.OPEN_MEMBERS or member in dim.MEMBERS[ud], (f.line, ud, member)
    lines = [f.line for f in group_facts]
    assert len(lines) == len(set(lines))


def _sum(facts, entity, datapoint, **ud):
    return sum((f.amount for f in facts if f.entity == entity.name and f.datapoint == datapoint
                and f.origin != "measured" and all(f.ud.get(k) == v for k, v in ud.items())), Decimal("0"))


@pytest.mark.parametrize("key", ["A", "B"])
def test_emission_facts_add_up_to_the_hand_calculation(fx, group_facts, key):
    entity, expected = fx.entities[key], FIXTURE["expected_totals_tonnes"][key]
    assert _sum(group_facts, entity, "ESRS26_E1-8_01") == Decimal(expected["scope1"])
    assert _sum(group_facts, entity, "ESRS26_E1-8_03") == Decimal(expected["scope2_location"])
    assert _sum(group_facts, entity, "ESRS26_E1-8_04", ud4="scope2_market") == Decimal(expected["scope2_market"])


@pytest.mark.parametrize("key", ["A", "B"])
def test_energy_facts_match_the_energy_mix(fx, group_facts, key):
    entity, expected = fx.entities[key], MIX[key]["totals"]
    energy = sum((f.amount for f in group_facts if f.entity == entity.name and f.line.startswith("ENR-")), Decimal("0"))
    assert energy == Decimal(expected["total"])
    for name, datapoint in [("renewable", "ESRS26_E1-7_04"), ("nuclear", "ESRS26_E1-7_03"), ("fossil", "ESRS26_E1-7_02")]:
        found = [f.amount for f in group_facts if f.entity == entity.name and f.datapoint == datapoint and f.line.startswith("MIX-")]
        assert found == [Decimal(expected[name])], (key, name)


def test_no_datapoint_is_counted_twice_by_the_calculation(group_facts):
    """The E1-7 total comes from the energy lines only; the mix gives only the split."""
    assert not [f for f in group_facts if f.line.startswith("MIX-") and f.datapoint == "ESRS26_E1-7_01"]


def test_input_lines_keep_their_number_and_point_to_their_datapoint(fx, group_facts):
    from datarequests.models import Answer

    gas = Answer.objects.get(entity=fx.entities["A"], requested_question__question__key="E1_3")
    fact = next(f for f in group_facts if f.line == f"ANS-{gas.id}")
    assert fact.datapoint == "ESRS26_E1-7_07" and fact.ud["ud1"] == "natural_gas" and fact.origin == "measured"
    assert fact.amount == gas.value and fact.unit == "m3" and fact.site == "Plant A1"


# Rights ------------------------------------------------------------------------------------------------------------

def test_entity_facts_hold_only_that_entity(fx, run):  # noqa: F811
    facts = services.facts(fx.users["user_a"], fx.groups["northwind"], run.period, entity=fx.entities["A"])
    assert facts and {f.entity for f in facts} == {fx.entities["A"].name}


@pytest.mark.parametrize("role, target", [("user_a", "B"), ("user_a", None), ("other_admin", "A"), ("other_admin", None)])
def test_facts_of_others_are_refused(fx, run, role, target):  # noqa: F811
    with pytest.raises(AccessDenied):
        services.facts(fx.users[role], fx.groups["northwind"], run.period, entity=fx.entities[target] if target else None)


def test_export_urls_follow_the_rights(fx, client_for, run):  # noqa: F811
    a, b, g = fx.entities["A"].id, fx.entities["B"].id, fx.groups["northwind"].id
    user_a = client_for(fx.users["user_a"])
    assert user_a.get(reverse("facts:entity_export", args=[a])).status_code == 200
    assert user_a.get(reverse("facts:entity_export", args=[b])).status_code == 403
    assert user_a.get(reverse("facts:group_export", args=[g])).status_code == 403
    assert client_for(fx.users["other_admin"]).get(reverse("facts:group_export", args=[g])).status_code in (403, 404)
    for role in ["admin", "reviewer", "auditor"]:
        assert client_for(fx.users[role]).get(reverse("facts:group_export", args=[g])).status_code == 200


# CSV ---------------------------------------------------------------------------------------------------------------

def _rows(content, delimiter):
    assert content.startswith("﻿")
    return list(csv.reader(io.StringIO(content[1:]), delimiter=delimiter))


def test_csv_has_names_descriptions_and_the_users_notation(fx, client_for, run):  # noqa: F811
    response = client_for(fx.users["admin"]).get(reverse("facts:group_export", args=[fx.groups["northwind"].id]))
    assert response["Content-Type"].startswith("text/csv") and "attachment" in response["Content-Disposition"]
    rows = _rows(response.content.decode("utf-8"), ";")
    assert rows[0][:8] == ["Entity", "Parent", "Period", "Scenario", "Datapoint", "Site", "Unit", "Origin"]
    assert rows[0][8] == "UD1 Gender / Energy carrier" and len(rows[0]) == len(dim.COLUMNS)
    assert rows[1][4].startswith("The official EFRAG datapoint ID") and all(rows[1])
    gas = next(r for r in rows[2:] if r[4] == "ESRS26_E1-7_07" and r[7] == "measured")
    assert gas[16] == "18.240" and gas[18].startswith("ESRS E1 §")
    assert AuditLogEntry.objects.filter(action=AuditAction.EXPORT, actor=fx.users["admin"]).exists()


def test_csv_in_1_234_56_style_uses_commas(fx, run):  # noqa: F811
    facts = services.facts(fx.users["admin"], fx.groups["northwind"], run.period)
    token = numbers.activate("en")
    try:
        rows = _rows(export.to_csv(facts), ",")
    finally:
        numbers.reset(token)
    gas = next(r for r in rows[2:] if r[4] == "ESRS26_E1-7_07" and r[7] == "measured")
    assert gas[16] == "18,240"
