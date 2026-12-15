"""The demo data (`manage.py load_demo`): everything material, every question answered, a calculation run, nothing submitted.
Expected values are calculated by hand: factors are from CO2emissiefactoren.nl 2026 (natural gas 1.779 kg per m3,
diesel B7 2.462 kg per litre)."""

from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from accounts.models import Role
from audit.models import AuditLogEntry
from calculations.models import CalculationRun
from core import demo_data
from datarequests import services as dr
from datarequests.models import Answer, DataRequest
from materiality.models import MaterialityAssessment
from materiality.services import item_is_material
from scope3.models import SpendLine
from submissions.models import EntitySubmission


@pytest.fixture
def demo(db):
    return demo_data.build()


def test_everything_is_material_and_every_question_is_answered(demo):
    assessment = MaterialityAssessment.objects.get(group=demo.group)
    assert assessment.status == "approved"
    assert all(item_is_material(item, assessment) for item in assessment.items.all())
    request = DataRequest.objects.get(group=demo.group)
    assert len(demo.entities) == 3
    for entity in demo.entities:
        statuses = dr.entity_status(request, entity)
        assert statuses and all(s.complete for s in statuses), entity.name
        assert dr.is_complete(request, entity, statuses)
        assert SpendLine.objects.filter(entity=entity, period=demo.period).count() == demo_data.SCOPE3_LINES_PER_ENTITY


def test_nothing_is_submitted_and_the_audit_trail_is_there(demo):
    assert not EntitySubmission.objects.exists()
    assert AuditLogEntry.objects.filter(action="create").count() > 500
    assert not Answer.objects.filter(entered_by__email__startswith="admin").exists()  # entered by the entity users
    roles = {u["role"] for u in demo.users}
    assert roles == {Role.GROUP_ADMIN, Role.GROUP_REVIEWER, Role.AUDITOR, Role.ENTITY_MANAGER, Role.ENTITY_USER}


def test_results_match_the_hand_calculation(demo):
    run = CalculationRun.objects.get(group=demo.group)
    # Plant Eindhoven: 18,000 m3 natural gas x 1.779 = 32,022 kg. Fleet of Demo Machining: 12,000 litres diesel x 2.462 = 29,544 kg.
    gas = run.emissions.get(entity__name="Demo Machining B.V.", site__name="Plant Eindhoven", question_key="E1_3", method="direct")
    diesel = run.emissions.get(entity__name="Demo Machining B.V.", question_key="E1_7", kind="diesel", method="direct")
    assert gas.kg_co2e == Decimal("32022") and diesel.kg_co2e == Decimal("29544")
    assert run.emissions.filter(scope=3, method="spend_based", status="ok").exists()
    # Fuels without a factor in the official files stay "factor missing": the tool never invents a factor.
    assert not run.emissions.filter(status="factor_missing").exclude(question_key__in=["E1_4", "E1_10"]).exists()


def test_command_prints_users_and_refuses_a_filled_database(db):
    out = StringIO()
    call_command("load_demo", stdout=out)
    text = out.getvalue()
    assert "admin@demo.example" in text and demo_data.PASSWORD in text
    with pytest.raises(CommandError):
        call_command("load_demo", stdout=StringIO())
