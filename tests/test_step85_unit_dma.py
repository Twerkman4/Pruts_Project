"""The DMA per sub-holding (step 85, SPEC 5.2): each DMA scope has its own DMA, one pair of thresholds is shared, a
sub-consolidation without its own DMA follows one (DMA from), and the group DMA is not filled in by hand."""

from datetime import date

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django_otp.plugins.otp_totp.models import TOTPDevice

from access.policy import AccessDenied, Action, decide
from accounts import services as account_services
from accounts.models import Role, User
from audit.models import AuditAction, AuditLogEntry
from materiality import services
from materiality.models import MaterialityAssessment, SubTopic, assessment_for, group_assessment, uses_unit_dma
from tenancy import rollover, services as tenancy_services
from tenancy.models import ReportingPeriod, UnitProcess


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def scopes(fx, group):
    """NL20 (DMA scope) > A; DE20 (DMA scope) > B; Other (adds up only, DMA from NL20) holds nothing yet."""
    admin = fx.users["admin"]
    nl20 = tenancy_services.create_unit(admin, group, "Group NL Holdco", code="NL20", process=UnitProcess.DMA_SCOPE)
    de20 = tenancy_services.create_unit(admin, group, "Group DE Holdco", code="DE20", process=UnitProcess.DMA_SCOPE)
    follower = tenancy_services.create_unit(admin, group, "Follower", dma_from=nl20)
    tenancy_services.update_entity(admin, fx.entities["A"], unit=nl20)
    tenancy_services.update_entity(admin, fx.entities["B"], unit=de20)
    return nl20, de20, follower


def _manager(fx, group, unit, email):
    user = User.objects.create_user(email=email, tenant=group.tenant, full_name="Sam Sub", password="Fixture-Password-1!",
                                    must_change_password=False)
    TOTPDevice.objects.create(user=user, name="Fixture authenticator", confirmed=True)
    account_services.assign_role(fx.users["admin"], user, Role.SUBHOLDING_MANAGER, group, unit=unit, valid_from=date(2026, 1, 1))
    return user


@pytest.fixture
def sam(fx, group, scopes):
    return _manager(fx, group, scopes[0], "sam@northwind.example")


def _fill(user, assessment, impact=4, financial=2):
    for item in assessment.items.all():
        services.assess_item(user, item, impact, financial, "Workshop with the sub-holding team.")


# DMA from ----------------------------------------------------------------------------------------------------

def test_dma_from_gives_entities_the_dma_scope_of_another_branch(fx, group, scopes):
    nl20, de20, follower = scopes
    from tenancy.models import Entity

    tenancy_services.update_entity(fx.users["admin"], fx.entities["A"], unit=follower)
    assert Entity.objects.get(pk=fx.entities["A"].pk).dma_node == nl20
    tenancy_services.update_unit(fx.users["admin"], follower, dma_from=de20)
    assert Entity.objects.get(pk=fx.entities["A"].pk).dma_node == de20


def test_dma_from_rules(fx, group, scopes):
    nl20, de20, follower = scopes
    admin = fx.users["admin"]
    with pytest.raises(ValidationError):  # not a DMA scope
        tenancy_services.update_unit(admin, follower, dma_from=follower)
    with pytest.raises(ValidationError):  # a DMA scope has its own DMA
        tenancy_services.update_unit(admin, de20, dma_from=nl20)
    child = tenancy_services.create_unit(admin, group, "Child", follower)
    with pytest.raises(ValidationError):  # the DMA scope hangs above it: it follows that one already
        tenancy_services.update_unit(admin, child, parent=nl20, dma_from=nl20)
    other = tenancy_services.create_unit(fx.users["other_admin"], fx.groups["othergroup"], "Elsewhere", process=UnitProcess.DMA_SCOPE)
    with pytest.raises(ValidationError):
        tenancy_services.update_unit(admin, follower, dma_from=other)


def test_followed_scope_keeps_its_process(fx, scopes):
    with pytest.raises(ValidationError):
        tenancy_services.update_unit(fx.users["admin"], scopes[0], process=UnitProcess.NONE)


def test_dma_from_is_in_the_audit_trail(fx, scopes):
    entry = AuditLogEntry.objects.filter(action=AuditAction.CREATE, object_type="tenancy.ConsolidationUnit").latest("id")
    assert entry.new_value["dma_from"] is not None


def test_followers_are_not_reported_as_without_dma_scope(fx, group, scopes):
    from tenancy.structure import entities_without_dma_scope

    tenancy_services.update_entity(fx.users["admin"], fx.entities["A"], unit=scopes[2])
    assert fx.entities["A"] not in entities_without_dma_scope(group)


# Starting and filling in ----------------------------------------------------------------------------------------

def test_start_per_scope_creates_group_row_and_unit_row(fx, group, period, scopes):
    nl20, de20, _ = scopes
    row = services.start_assessment(fx.users["admin"], group, period, nl20)
    assert row.unit == nl20 and row.items.count() == SubTopic.objects.filter(topic__catalogue=row.catalogue).count()
    top = group_assessment(period)
    assert top is not None and top.unit is None and top.items.count() == 0  # thresholds only
    assert services.start_assessment(fx.users["admin"], group, period, nl20) == row  # once
    other = services.start_assessment(fx.users["admin"], group, period, de20)
    assert other != row and assessment_for(de20, period) == other
    assert uses_unit_dma(group)


def test_group_dma_is_derived_not_entered(fx, group, period, scopes):
    services.start_assessment(fx.users["admin"], group, period, scopes[0])
    top = group_assessment(period)
    with pytest.raises(services.DMARuleError):
        services.approve(fx.users["admin"], top)
    with pytest.raises(services.DMARuleError):
        services.add_entity_specific_topic(fx.users["admin"], top, "X", "Y")
    fresh = fx.groups["northwind"]
    assert group_assessment(period).items.count() == 0 and fresh


def test_start_group_dma_refused_when_there_are_scopes(fx, group, period, scopes):
    with pytest.raises(services.DMARuleError):
        services.start_assessment(fx.users["admin"], group, period)


def test_unit_must_be_a_dma_scope(fx, group, period, scopes):
    with pytest.raises(AccessDenied):
        services.start_assessment(fx.users["admin"], group, period, scopes[2])


def test_manager_fills_in_and_approves_own_dma(fx, group, period, scopes, sam):
    row = services.start_assessment(sam, group, period, scopes[0])
    _fill(sam, row)
    services.approve(sam, row)
    row.refresh_from_db()
    assert row.is_approved and row.approved_by == sam
    with pytest.raises(AccessDenied):  # locked
        services.assess_item(sam, row.items.first(), 1, 1, "again")
    with pytest.raises(AccessDenied):  # only the admin reopens
        services.reopen(sam, row, "I want to")
    services.reopen(fx.users["admin"], row, "A score was wrong.")
    row.refresh_from_db()
    assert not row.is_approved


def test_manager_cannot_touch_another_scope_or_the_group(fx, group, period, scopes, sam):
    de20_row = services.start_assessment(fx.users["admin"], group, period, scopes[1])
    with pytest.raises(AccessDenied):
        services.assess_item(sam, de20_row.items.first(), 3, 3, "no")
    with pytest.raises(AccessDenied):
        services.start_assessment(sam, group, period, scopes[1])
    with pytest.raises(AccessDenied):
        services.set_group_thresholds(sam, group, period, 2, 2)


def test_audit_records_unit_on_create(fx, group, period, scopes):
    services.start_assessment(fx.users["admin"], group, period, scopes[0])
    entry = AuditLogEntry.objects.filter(object_type="materiality.MaterialityAssessment", action=AuditAction.CREATE).latest("id")
    assert entry.new_value["unit"] == scopes[0].label


# Thresholds --------------------------------------------------------------------------------------------------

def test_one_pair_of_thresholds_for_all_scopes(fx, group, period, scopes):
    admin = fx.users["admin"]
    services.set_group_thresholds(admin, group, period, 4, 5)  # before any sub-holding has started
    a = services.start_assessment(admin, group, period, scopes[0])
    assert (a.impact_threshold, a.financial_threshold) == (4, 5)
    b = services.start_assessment(admin, group, period, scopes[1])
    services.set_group_thresholds(admin, group, period, 2, 2)
    for row in (a, b, group_assessment(period)):
        row.refresh_from_db()
        assert (row.impact_threshold, row.financial_threshold) == (2, 2)


def test_thresholds_locked_while_a_scope_is_approved(fx, group, period, scopes):
    admin = fx.users["admin"]
    row = services.start_assessment(admin, group, period, scopes[0])
    _fill(admin, row)
    services.approve(admin, row)
    with pytest.raises(services.DMARuleError):
        services.set_group_thresholds(admin, group, period, 5, 5)


def test_a_scope_cannot_set_thresholds_itself(fx, group, period, scopes):
    row = services.start_assessment(fx.users["admin"], group, period, scopes[0])
    with pytest.raises(services.DMARuleError):
        services.set_thresholds(fx.users["admin"], row, 2, 2)


# Applies to ------------------------------------------------------------------------------------------------------

def test_applies_to_is_limited_to_the_scope_and_its_followers(fx, group, period, scopes):
    nl20, de20, follower = scopes
    admin = fx.users["admin"]
    row = services.start_assessment(admin, group, period, nl20)
    item = row.items.first()
    services.set_scope(admin, item, False, [], [fx.entities["A"]])
    services.set_scope(admin, item, False, [follower], [])
    with pytest.raises(services.DMARuleError):
        services.set_scope(admin, item, False, [], [fx.entities["B"]])
    with pytest.raises(services.DMARuleError):
        services.set_scope(admin, item, False, [de20], [])


# Screens ---------------------------------------------------------------------------------------------------------

def test_group_page_lists_the_scopes(fx, client_for, group, period, scopes):
    page = client_for(fx.users["admin"]).get(reverse("materiality:overview", args=[group.id])).content.decode()
    assert "NL20" in page and "DE20" in page and "Follower" in page  # follower shown as 'also used by'
    assert reverse("materiality:overview_unit", args=[group.id, scopes[0].id]) in page


def test_thresholds_form_on_group_page_creates_group_row(fx, client_for, group, period, scopes):
    client = client_for(fx.users["admin"])
    response = client.post(reverse("materiality:thresholds", args=[group.id, period.id]), {"impact_threshold": 4, "financial_threshold": 4})
    assert response.status_code == 302
    assert group_assessment(period).impact_threshold == 4


def test_unit_page_start_fill_and_result(fx, client_for, group, period, scopes, sam):
    client = client_for(sam)
    url = reverse("materiality:overview_unit", args=[group.id, scopes[0].id])
    assert client.get(url).status_code == 200
    assert client.post(reverse("materiality:start_unit", args=[group.id, scopes[0].id, period.id])).status_code == 302
    row = assessment_for(scopes[0], period)
    page = client.get(url).content.decode()
    assert "Group NL Holdco" in page
    item = row.items.first()
    response = client.post(reverse("materiality:item_detail", args=[group.id, item.id]),
                           {"impact_score": 3, "financial_score": 3, "justification": "Because."})
    assert response.status_code == 302
    item.refresh_from_db()
    assert item.impact_score == 3 and item.updated_by == sam
    assert client.get(reverse("materiality:result_unit", args=[group.id, scopes[0].id, period.id])).status_code == 200
    assert client.get(reverse("materiality:result_xlsx_unit", args=[group.id, scopes[0].id, period.id])).status_code == 200
    assert client.get(reverse("materiality:result_docx_unit", args=[group.id, scopes[0].id, period.id])).status_code == 200


def test_manager_is_refused_on_other_scope_and_group_pages(fx, client_for, group, period, scopes, sam):
    row = services.start_assessment(fx.users["admin"], group, period, scopes[1])
    client = client_for(sam)
    item = row.items.first()
    for url in (
        reverse("materiality:overview", args=[group.id]),
        reverse("materiality:overview_unit", args=[group.id, scopes[1].id]),
        reverse("materiality:result_unit", args=[group.id, scopes[1].id, period.id]),
        reverse("materiality:item_detail", args=[group.id, item.id]),
    ):
        assert client.get(url).status_code == 403, url
    for url in (
        reverse("materiality:start_unit", args=[group.id, scopes[1].id, period.id]),
        reverse("materiality:approve_unit", args=[group.id, scopes[1].id, period.id]),
        reverse("materiality:iro_add", args=[group.id, item.id]),
        reverse("materiality:item_scope", args=[group.id, item.id]),
        reverse("materiality:thresholds", args=[group.id, period.id]),
    ):
        assert client.post(url, {}).status_code == 403, url
    top = group_assessment(period)
    assert client.get(reverse("materiality:result", args=[group.id, period.id])).status_code == 403
    assert top is not None


def test_missing_and_foreign_items_answer_alike(fx, client_for, group, period, scopes, sam):
    client = client_for(sam)
    assert client.get(reverse("materiality:item_detail", args=[group.id, 999999])).status_code == 403


def test_other_tenant_is_refused(fx, client_for, group, period, scopes):
    services.start_assessment(fx.users["admin"], group, period, scopes[0])
    other = client_for(fx.users["other_admin"])
    assert other.get(reverse("materiality:overview_unit", args=[group.id, scopes[0].id])).status_code in (403, 404)


def test_group_pages_unchanged_without_scopes(fx, client_for, group, period):
    row = services.start_assessment(fx.users["admin"], group, period)
    assert row.unit is None and not uses_unit_dma(group)
    page = client_for(fx.users["admin"]).get(reverse("materiality:overview", args=[group.id])).content.decode()
    assert "Thresholds" in page or "thresholds" in page


def test_unit_page_for_a_unit_that_is_not_a_scope_is_refused(fx, client_for, group, scopes):
    assert client_for(fx.users["admin"]).get(reverse("materiality:overview_unit", args=[group.id, scopes[2].id])).status_code == 403


def test_group_readers_ignore_unit_rows(fx, group, period, scopes):
    from esrs.services import dma_approved

    admin = fx.users["admin"]
    row = services.start_assessment(admin, group, period, scopes[0])
    _fill(admin, row)
    services.approve(admin, row)
    assert not dma_approved(period)  # the group DMA follows in step 86


# Rollover --------------------------------------------------------------------------------------------------------

def test_rollover_copies_every_dma(fx, group, period, scopes):
    admin = fx.users["admin"]
    row = services.start_assessment(admin, group, period, scopes[0])
    _fill(admin, row)
    services.approve(admin, row)
    services.start_assessment(admin, group, period, scopes[1])
    nxt = ReportingPeriod.objects.create(group=group, name="FY2027", start_date=date(2027, 1, 1), end_date=date(2027, 12, 31),
                                         status="draft", esrs_version="Delegated Regulation (EU) 2026/1563")
    rollover.start_from_previous(admin, nxt)
    rows = MaterialityAssessment.objects.filter(period=nxt)
    assert {r.unit_id for r in rows} == {None, scopes[0].id, scopes[1].id}
    assert all(not r.is_approved for r in rows)


# Guard: nobody reads "the DMA of the period" without saying which one -------------------------------------------

def test_no_direct_reads_of_the_period_dma():
    """With sub-holding DMAs a period holds several rows. Every read outside the DMA app names the unit (or goes through
    group_assessment / assessment_for), so no page picks a sub-holding DMA for the group by accident."""
    import re
    from pathlib import Path

    src = Path(__file__).resolve().parent.parent / "src"
    bad = []
    for path in src.rglob("*.py"):
        if "migrations" in path.parts or path.parts[-2] == "materiality":
            continue
        for number, line in enumerate(path.read_text().splitlines(), 1):
            if re.search(r"MaterialityAssessment\.objects\.(filter|get)\(period", line) and "unit" not in line and "**owner" not in line:
                bad.append(f"{path.relative_to(src)}:{number}")
    assert bad == []


# Step 85b: a DMA on any node, DMA scopes inside each other ---------------------------------------------------

@pytest.fixture
def nested(fx, group, scopes):
    """NL20 (scope) > Inner (scope) > B2; A sits directly in NL20; B gets its own DMA."""
    from tenancy.models import Entity

    nl20, de20, follower = scopes
    admin = fx.users["admin"]
    inner = tenancy_services.create_unit(admin, group, "Inner", nl20, code="NL21", process=UnitProcess.DMA_SCOPE)
    tenancy_services.update_entity(admin, fx.entities["B"], unit=inner)
    tenancy_services.update_entity(admin, fx.entities["B"], own_dma=True)
    return nl20, inner, Entity.objects.get(pk=fx.entities["B"].pk), Entity.objects.get(pk=fx.entities["A"].pk)


def test_dma_owner_is_the_nearest_dma(fx, nested):
    nl20, inner, b, a = nested
    assert b.dma_owner == b  # own DMA wins
    assert a.dma_owner == nl20
    tenancy_services.update_entity(fx.users["admin"], b, own_dma=False)
    from tenancy.models import Entity

    assert Entity.objects.get(pk=b.pk).dma_owner == inner  # the inner scope is nearer than NL20


def test_coverage_leaves_out_inner_scopes_and_own_dma_entities(fx, nested):
    from tenancy.structure import dma_coverage

    nl20, inner, b, a = nested
    units, entities = dma_coverage(nl20)
    assert nl20.id in units and inner.id not in units
    assert entities == {a.id}  # B has its own DMA, and sits in Inner anyway
    inner_units, inner_entities = dma_coverage(inner)
    assert inner.id in inner_units and inner_entities == set()  # B has its own DMA


def test_own_dma_cannot_be_removed_while_the_dma_exists(fx, group, period, nested):
    admin = fx.users["admin"]
    b = nested[2]
    row = services.start_assessment(admin, group, period, entity=b)
    assert row.entity == b and row.unit is None
    with pytest.raises(ValidationError):
        tenancy_services.update_entity(admin, b, own_dma=False)


def test_entity_dma_start_fill_and_approve_by_its_entity_manager(fx, group, period, nested):
    em = fx.users["manager_b"]
    b = nested[2]
    row = services.start_assessment(em, group, period, entity=b)
    _fill(em, row)
    services.approve(em, row)
    row.refresh_from_db()
    assert row.is_approved and row.approved_by == em
    with pytest.raises(AccessDenied):
        services.reopen(em, row, "no")
    with pytest.raises(AccessDenied):  # an entity user fills in data, not the DMA
        services.start_assessment(fx.users["user_b"], group, period, entity=b)


def test_applies_to_of_an_entity_dma_is_that_entity(fx, group, period, nested):
    admin = fx.users["admin"]
    b = nested[2]
    row = services.start_assessment(admin, group, period, entity=b)
    item = row.items.first()
    with pytest.raises(services.DMARuleError):
        services.set_scope(admin, item, False, [], [fx.entities["A"]])
    assert services.covered_scope(row) == {"all": False, "units": [], "entities": [b.id]}


def test_approval_record_writes_out_the_covered_nodes(fx, group, period, nested):
    admin = fx.users["admin"]
    nl20, inner, b, a = nested
    row = services.start_assessment(admin, group, period, nl20)
    _fill(admin, row, impact=5, financial=5)
    services.approve(admin, row)
    row.refresh_from_db()
    scope = row.approval_record["results"][0]["scope"]
    assert scope["all"] is False and scope["entities"] == [a.id] and inner.id not in scope["units"]


def test_outer_manager_cannot_fill_in_the_inner_dma(fx, group, period, nested, sam):
    nl20, inner, b, a = nested
    assert decide(sam, Action.VIEW_DMA, inner, period)  # reads
    assert not decide(sam, Action.EDIT_DMA, inner, period)
    assert decide(sam, Action.EDIT_DMA, nl20, period)


def test_entity_dma_pages(fx, client_for, group, period, nested):
    b = nested[2]
    client = client_for(fx.users["manager_b"])
    assert client.get(reverse("materiality:overview_entity", args=[group.id, b.id])).status_code == 200
    assert client.post(reverse("materiality:start_entity", args=[group.id, b.id, period.id])).status_code == 302
    row = MaterialityAssessment.objects.get(period=period, entity=b)
    page = client.get(reverse("materiality:overview_entity", args=[group.id, b.id])).content.decode()
    assert b.name in page
    item = row.items.first()
    assert client.post(reverse("materiality:item_detail", args=[group.id, item.id]),
                       {"impact_score": 2, "financial_score": 2, "justification": "Own view."}).status_code == 302
    assert client.get(reverse("materiality:result_entity", args=[group.id, b.id, period.id])).status_code == 200
    # another entity's manager and the group page are refused
    other = client_for(fx.users["manager_a"])
    assert other.get(reverse("materiality:overview_entity", args=[group.id, b.id])).status_code == 403
    assert other.get(reverse("materiality:item_detail", args=[group.id, item.id])).status_code == 403
    assert client.get(reverse("materiality:overview", args=[group.id])).status_code == 403


def test_group_page_lists_entities_with_their_own_dma(fx, client_for, group, period, nested):
    page = client_for(fx.users["admin"]).get(reverse("materiality:overview", args=[group.id])).content.decode()
    assert nested[2].name in page


def test_without_dma_warning_counts_own_dma(fx, group, nested):
    from tenancy.structure import entities_without_dma_scope

    tenancy_services.update_entity(fx.users["admin"], nested[3], unit=None)  # A leaves every DMA scope
    assert nested[3] in entities_without_dma_scope(group)
