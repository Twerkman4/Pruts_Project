"""Start a new period from the previous one (SPEC 5.11, tasks/step-41-start-from-previous-period.md)."""

from datetime import date
from decimal import Decimal

import pytest
from django.apps import apps
from django.urls import reverse

from access.policy import AccessDenied
from audit.models import AuditLogEntry
from disclosures import services as ds
from disclosures.models import DisclosureSection, NarrativeAnswer, Policy, Target
from esrs import services as esrs_services
from esrs.models import DatapointAnswer, PhaseInChoice, PhaseInColumn
from materiality import services as dma_services
from materiality.models import IRO, MaterialityAssessment
from scope3 import services as scope3_services
from scope3.models import Scope3Category
from tenancy import rollover
from tenancy.models import ReportingPeriod
from tests.test_disclosures import _complete, _dma

VERSION = "Delegated Regulation (EU) 2026/1563"
PHASE_IN_DATAPOINT = "ESRS26_SBM-3_04"  # has a phase-in for other undertakings


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def source(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def new_period(fx, group, source):
    return ReportingPeriod.objects.create(group=group, name="FY2027", start_date=date(2027, 1, 1), end_date=date(2027, 12, 31),
                                          status="draft", esrs_version=VERSION)


@pytest.fixture
def filled(fx, group, source):
    """FY2026 with an approved DMA, an approved-ready E1 section, an amount, a phase-in choice and a scope 3 status."""
    admin = fx.users["admin"]
    dma, iros = _dma(fx, group, source)
    section = ds.start_section(admin, group, source)
    target = _complete(fx, section, (dma, iros))
    ds.save_answer(admin, section, "ESRS26_E1-1_02", "gas", amount=Decimal("12500.10"))
    item = dma.items.get(sub_topic__code="E1.1")
    dma_services.reopen(admin, dma, "Scope change")
    dma_services.set_scope(admin, item, False, entities=[fx.entities["A"]])
    dma_services.approve(admin, dma)
    esrs_services.set_group_column(admin, source, "other_undertakings")
    esrs_services.set_omitted(admin, source, PHASE_IN_DATAPOINT, True, "Phase-in, first year.")
    DatapointAnswer.objects.create(period=source, datapoint_id="ESRS26_E1-8_05", value=Decimal("12.5"), updated_by=admin)
    scope3_services.set_category_status(admin, source, 9, "not_relevant", "We sell no transport.")
    return {"dma": dma, "iros": iros, "section": section, "target": target}


def test_every_period_table_is_copied_or_skipped_on_purpose():
    period_model = apps.get_model("tenancy", "ReportingPeriod")
    found, changed = {period_model}, True
    while changed:
        changed = False
        for model in apps.get_models():
            if model in found:
                continue
            if any((f.many_to_one or f.one_to_one) and f.related_model in found for f in model._meta.fields):
                found.add(model)
                changed = True
    labels = {m._meta.label for m in found} - {"tenancy.ReportingPeriod"}
    assert labels == set(rollover.COPIED) | set(rollover.NOT_COPIED)
    assert not set(rollover.COPIED) & set(rollover.NOT_COPIED)


def test_copies_the_dma_as_a_draft_with_the_same_outcome(fx, filled, new_period, source):
    admin = fx.users["admin"]
    rollover.start_from_previous(admin, new_period)
    new = MaterialityAssessment.objects.get(period=new_period)
    assert new.status == "draft" and new.approved_at is None and new.approval_record is None
    old = filled["dma"]
    pairs = {(i.code, i.impact_score, i.financial_score, i.justification) for i in old.items.select_related("sub_topic")}
    assert {(i.code, i.impact_score, i.financial_score, i.justification) for i in new.items.select_related("sub_topic")} == pairs
    item = new.items.get(sub_topic__code="E1.1")
    assert not item.applies_to_all and list(item.applies_to_entities.all()) == [fx.entities["A"]]
    assert sorted(item.iros.values_list("description", flat=True)) == sorted(i.description for i in old.items.get(sub_topic__code="E1.1").iros.all())
    assert not IRO.objects.filter(item__assessment=new).filter(pk__in=[i.pk for i in filled["iros"].values()]).exists()
    dma_services.approve(admin, new)

    def material(a):
        return {(r["code"], r["material"]) for topic in dma_services.results(a) for r in topic.items}

    assert material(new) == material(old) and ("E1.1", True) in material(new)


def test_copies_texts_and_links_but_no_numbers(fx, filled, new_period):
    rollover.start_from_previous(fx.users["admin"], new_period)
    section = DisclosureSection.objects.get(period=new_period, topic_code="E1")
    assert section.status == "draft" and section.approval_record is None
    assert section.has_transition_plan is False
    assert not NarrativeAnswer.objects.filter(section=section, datapoint_id="ESRS26_E1-1_02").exists()
    assert NarrativeAnswer.objects.filter(section=section, datapoint_id="ESRS26_E1-3_03").count() == 3
    assert not NarrativeAnswer.objects.filter(section=section, amount__isnull=False).exists()
    policy = Policy.objects.get(section=section)
    new_iros = set(IRO.objects.filter(item__assessment__period=new_period).values_list("id", flat=True))
    assert set(policy.iros.values_list("id", flat=True)) <= new_iros and policy.iros.exists()
    risk = section.risk_classifications.get()
    assert risk.iro_id in new_iros
    target = Target.objects.get(section=section)
    assert [(v.kind, v.year, v.value) for v in target.values.all()] == [("target", 2030, Decimal("150.0000"))]
    assert not DatapointAnswer.objects.filter(period=new_period, value__isnull=False).exists()
    assert DatapointAnswer.objects.filter(period=new_period, not_applicable=True).count() == DatapointAnswer.objects.filter(
        period=filled["section"].period, not_applicable=True).count()


def test_copies_phase_in_and_scope3_status(fx, filled, new_period):
    rollover.start_from_previous(fx.users["admin"], new_period)
    assert PhaseInColumn.objects.get(period=new_period).category == "other_undertakings"
    choice = PhaseInChoice.objects.get(period=new_period)
    assert (choice.datapoint_id, choice.omitted, choice.reason) == (PHASE_IN_DATAPOINT, True, "Phase-in, first year.")
    c = Scope3Category.objects.get(period=new_period)
    assert (c.number, c.status, c.reason) == (9, "not_relevant", "We sell no transport.")


def test_source_is_not_changed_and_everything_is_logged(fx, filled, new_period, source):
    before = MaterialityAssessment.objects.get(period=source)
    result = rollover.start_from_previous(fx.users["admin"], new_period)
    after = MaterialityAssessment.objects.get(period=source)
    assert (before.status, before.approved_at) == (after.status, after.approved_at)
    new_period.refresh_from_db()
    assert new_period.started_from == source
    logged = AuditLogEntry.objects.filter(reason="Copied from FY2026")
    assert logged.count() == result.total + 1
    assert logged.filter(object_type="materiality.MaterialityAssessment").get().new_value["copied_from"] == "FY2026"


def test_only_once_and_only_for_an_empty_period(fx, filled, new_period):
    admin = fx.users["admin"]
    assert rollover.can_start(new_period)
    rollover.start_from_previous(admin, new_period)
    with pytest.raises(rollover.RolloverError, match="already_started"):
        rollover.start_from_previous(admin, new_period)
    other = ReportingPeriod.objects.create(group=new_period.group, name="FY2028", start_date=date(2028, 1, 1),
                                           end_date=date(2028, 12, 31), esrs_version=VERSION)
    from esrs.models import PhaseInColumn

    PhaseInColumn.objects.create(period=other, category="other_undertakings", changed_by=admin)  # any data makes it not empty
    with pytest.raises(rollover.RolloverError, match="not_empty"):
        rollover.start_from_previous(admin, other)


def test_needs_a_previous_period_and_an_open_or_draft_period(fx, group, source, new_period):
    with pytest.raises(rollover.RolloverError, match="no_previous"):
        rollover.start_from_previous(fx.users["admin"], source)
    new_period.status = "closed"
    new_period.save()
    with pytest.raises(rollover.RolloverError, match="closed"):
        rollover.start_from_previous(fx.users["admin"], new_period)


def test_previous_period_is_the_one_that_ends_last_before_the_start(fx, group, source, new_period):
    assert new_period.previous() == source
    assert source.previous() is None


@pytest.mark.parametrize("role", ["reviewer", "auditor", "manager_a", "user_a", "other_admin"])
def test_only_the_group_admin_can_start(fx, filled, new_period, role):
    with pytest.raises(AccessDenied):
        rollover.start_from_previous(fx.users[role], new_period)
    assert not MaterialityAssessment.objects.filter(period=new_period).exists()


def test_periods_page_offers_the_button_and_runs_it(fx, client_for, filled, new_period, group):
    client = client_for(fx.users["admin"])
    page = client.get(reverse("tenancy:period_list", args=[group.id])).content.decode()
    assert "Start from FY2026" in page
    response = client.post(reverse("tenancy:period_start_from_previous", args=[group.id, new_period.id]), follow=True)
    assert "is started from FY2026" in response.content.decode()
    assert "Started from FY2026" in response.content.decode()
    assert "Start from FY2026" not in response.content.decode()


@pytest.mark.parametrize("role", ["reviewer", "manager_a", "other_admin"])
def test_the_button_url_is_refused_for_other_roles(fx, client_for, filled, new_period, group, role):
    response = client_for(fx.users[role]).post(reverse("tenancy:period_start_from_previous", args=[group.id, new_period.id]))
    assert response.status_code in (403, 404)
    assert not MaterialityAssessment.objects.filter(period=new_period).exists()
