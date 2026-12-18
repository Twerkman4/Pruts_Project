"""The derived DMA of the top (step 86, SPEC 5.2): per sub-topic the highest scores of the approved DMAs of the parts,
approved by the group admin once every needed part is approved, ended when a part is reopened. The IROs stay with the parts."""

import pytest
from django.urls import reverse

from access.policy import AccessDenied
from audit.models import AuditAction, AuditLogEntry
from materiality import report, services
from materiality.models import IRO, group_assessment
from tenancy import services as tenancy_services
from tenancy.models import Entity, UnitProcess

JUSTIFY = "Workshop of the part."


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def parts(fx, group, period):
    """NL20 (DMA scope) > A; B has its own DMA, directly under the group; both DMAs started."""
    admin = fx.users["admin"]
    nl20 = tenancy_services.create_unit(admin, group, "Group NL Holdco", code="NL20", process=UnitProcess.DMA_SCOPE)
    tenancy_services.update_entity(admin, fx.entities["A"], unit=nl20)
    tenancy_services.update_entity(admin, fx.entities["B"], unit=None, own_dma=True)
    b = Entity.objects.get(pk=fx.entities["B"].pk)
    nl = services.start_assessment(admin, group, period, nl20)
    own = services.start_assessment(admin, group, period, entity=b)
    return nl, own


def _fill(user, assessment, scores):
    """scores: {sub-topic code: (impact, financial)}; every other sub-topic gets (1, 1)."""
    for item in assessment.items.select_related("sub_topic"):
        impact, financial = scores.get(item.code, (1, 1))
        services.assess_item(user, item, impact, financial, JUSTIFY)


def _approve_parts(fx, parts, nl_scores, own_scores):
    admin = fx.users["admin"]
    nl, own = parts
    _fill(admin, nl, nl_scores)
    _fill(admin, own, own_scores)
    services.approve(admin, nl)
    services.approve(admin, own)


def _code(group_row, index):
    return list(group_row.items.filter(sub_topic__isnull=False).order_by("sub_topic__topic__order", "sub_topic__order"))[index]


def test_top_cannot_be_approved_before_every_part(fx, period, parts):
    admin = fx.users["admin"]
    nl, own = parts
    _fill(admin, nl, {})
    services.approve(admin, nl)
    with pytest.raises(services.DMARuleError):
        services.approve(admin, group_assessment(period))
    labels = [label for label, a in services.required_parts(nl.group, period) if a is None or not a.is_approved]
    assert labels == [own.entity.label]


def test_highest_scores_and_material_with_shared_thresholds(fx, period, parts):
    nl, own = parts
    first = nl.items.select_related("sub_topic").order_by("sub_topic__topic__order", "sub_topic__order").first().code
    second = nl.items.select_related("sub_topic").order_by("sub_topic__topic__order", "sub_topic__order")[1].code
    _approve_parts(fx, parts, {first: (4, 1), second: (2, 2)}, {first: (2, 3), second: (1, 1)})
    top = group_assessment(period)
    services.approve(fx.users["admin"], top)
    top.refresh_from_db()
    assert top.is_approved
    a, b = _code(top, 0), _code(top, 1)
    assert (a.impact_score, a.financial_score) == (4, 3)  # highest of each, taken separately
    assert services.item_is_material(a, top) and not services.item_is_material(b, top)
    assert "NL20 Group NL Holdco (4, 1)" in a.justification


def test_applies_to_comes_from_the_dma_that_applies(fx, group, period, parts):
    nl, own = parts
    first = nl.items.select_related("sub_topic").order_by("sub_topic__topic__order", "sub_topic__order").first().code
    _approve_parts(fx, parts, {first: (5, 1)}, {})  # material for NL20 only
    top = group_assessment(period)
    services.approve(fx.users["admin"], top)
    item = _code(top, 0)
    covered = set(item.applies_to_entities.values_list("id", flat=True))
    following_top = {e.id for e in Entity.objects.filter(group=group) if e.dma_owner is None}
    assert fx.entities["A"].id in covered and fx.entities["B"].id not in covered
    assert following_top <= covered  # entities without a DMA of their own follow the top
    assert services.covers_labels(item) == ["NL20 Group NL Holdco"]
    # the data request reads the stored scope: B is not asked
    from datarequests.services import scopes_of

    top.refresh_from_db()
    scope = scopes_of(top)[item.code]
    assert fx.entities["B"].id not in services.scope_entity_ids(group, scope)


def test_iros_stay_with_the_parts(fx, period, parts):
    admin = fx.users["admin"]
    nl, own = parts
    first_item = nl.items.select_related("sub_topic").order_by("sub_topic__topic__order", "sub_topic__order").first()
    _fill(admin, nl, {first_item.code: (5, 5)})
    iro = services.add_iro(admin, first_item, description="Emissions of the fleet", iro_type="impact", actuality="actual",
                           effect="negative", value_chain_location="own_operations", time_horizon="short")
    services.approve(admin, nl)
    _fill(admin, own, {})
    services.approve(admin, own)
    top = group_assessment(period)
    services.approve(admin, top)
    item = _code(top, 0)
    assert list(item.iros.all()) == []
    assert list(services.iros_of([item])) == [iro]
    row = next(r for r in report.rows(top) if r.code == item.code)
    assert row.iros == [iro] and row.covers == ["NL20 Group NL Holdco"]
    from disclosures.services import topic_status

    assert iro in topic_status(period, first_item.sub_topic.topic.code).iros


def test_reopening_a_part_ends_the_top(fx, period, parts):
    admin = fx.users["admin"]
    _approve_parts(fx, parts, {}, {})
    top = group_assessment(period)
    services.approve(admin, top)
    services.reopen(admin, parts[0], "A score was wrong.")
    top.refresh_from_db()
    assert not top.is_approved and "NL20" in top.reopen_reason
    entry = AuditLogEntry.objects.filter(action=AuditAction.REOPEN, object_type="materiality.MaterialityAssessment",
                                         object_id=str(top.pk)).latest("id")
    assert "NL20" in entry.reason
    # approve again: the derivation is rebuilt, not doubled
    services.approve(admin, parts[0])
    services.approve(admin, top)
    count = top.items.count()
    services.reopen(admin, top, "Check again.")
    services.approve(admin, top)
    assert top.items.count() == count


def test_the_top_stays_closed_for_hand_input(fx, period, parts):
    admin = fx.users["admin"]
    _approve_parts(fx, parts, {}, {})
    top = group_assessment(period)
    services.approve(admin, top)
    services.reopen(admin, top, "Look again.")
    with pytest.raises(services.DMARuleError):
        services.assess_item(admin, top.items.first(), 5, 5, "by hand")
    with pytest.raises(services.DMARuleError):
        services.add_iro(admin, top.items.first(), description="x", iro_type="risk", value_chain_location="upstream",
                         time_horizon="long")


def test_only_the_group_admin_approves_the_top(fx, period, parts):
    _approve_parts(fx, parts, {}, {})
    top = group_assessment(period)
    for key in ("reviewer", "manager_a", "manager_b"):
        with pytest.raises(AccessDenied):
            services.approve(fx.users[key], top)


def test_group_readers_see_the_approved_top(fx, period, parts):
    from esrs.services import dma_approved

    _approve_parts(fx, parts, {}, {})
    assert not dma_approved(period)
    services.approve(fx.users["admin"], group_assessment(period))
    assert dma_approved(period)


def test_group_page_shows_preview_and_approval(fx, client_for, group, period, parts):
    client = client_for(fx.users["admin"])
    url = reverse("materiality:overview", args=[group.id])
    page = client.get(url).content.decode()
    assert "Waiting for the approval of" in page
    _approve_parts(fx, parts, {}, {})
    page = client.get(url).content.decode()
    assert "DMA of the group, derived" in page and reverse("materiality:approve", args=[group.id, period.id]) in page
    assert client.post(reverse("materiality:approve", args=[group.id, period.id])).status_code == 302
    assert group_assessment(period).is_approved
    assert client.get(reverse("materiality:result", args=[group.id, period.id])).status_code == 200
    assert client.get(reverse("materiality:result_docx", args=[group.id, period.id])).status_code == 200


def test_statement_has_the_covers_line(fx, group, period, parts):
    nl, own = parts
    e1 = nl.items.select_related("sub_topic__topic").filter(sub_topic__topic__code="E1").first().code
    _approve_parts(fx, parts, {e1: (5, 5)}, {})
    services.approve(fx.users["admin"], group_assessment(period))
    from facts.statement import Statement

    lines = Statement(fx.users["admin"], group, period)._covers_lines("E1")
    assert lines and "Covers the entities of: NL20 Group NL Holdco" in lines[0]
