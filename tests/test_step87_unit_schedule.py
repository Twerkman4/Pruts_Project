"""Step 87: an own open-on date and deadline per sub-consolidation (SPEC 5.3)."""

from datetime import date

import pytest
from django.urls import reverse

from access.policy import AccessDenied
from audit.models import AuditLogEntry
from datarequests import services
from datarequests.models import UnitSchedule
from tenancy import services as tenancy_services
from tenancy.models import Entity

from .test_datarequests import DEADLINE, start  # noqa: F401  (fixtures: period comes from the same module)
from .test_datarequests import period  # noqa: F401


@pytest.fixture
def tree(fx, period):
    admin = fx.users["admin"]
    group = fx.groups["northwind"]
    top = tenancy_services.create_unit(admin, group, "Top")
    child = tenancy_services.create_unit(admin, group, "Child", top)
    tenancy_services.update_entity(admin, fx.entities["A"], unit=child)
    return top, child


def test_without_schedule_the_request_deadline_applies(fx, period, tree):
    request = start(fx, period)
    entity = Entity.objects.get(pk=fx.entities["A"].pk)
    assert services.schedule_for(request, entity) == {"opens_on": None, "deadline": DEADLINE}


def test_nearest_unit_sets_each_date(fx, period, tree):
    top, child = tree
    request = start(fx, period)
    admin = fx.users["admin"]
    services.set_schedule(admin, request, top, date(2027, 1, 5), date(2027, 2, 1))
    entity = Entity.objects.get(pk=fx.entities["A"].pk)
    assert services.schedule_for(request, entity) == {"opens_on": date(2027, 1, 5), "deadline": date(2027, 2, 1)}
    services.set_schedule(admin, request, child, None, date(2027, 1, 20))
    assert services.schedule_for(request, entity) == {"opens_on": date(2027, 1, 5), "deadline": date(2027, 1, 20)}


def test_empty_dates_remove_the_schedule_and_changes_are_logged(fx, period, tree):
    top, _ = tree
    request = start(fx, period)
    admin = fx.users["admin"]
    services.set_schedule(admin, request, top, None, date(2027, 2, 1))
    assert UnitSchedule.objects.filter(request=request).count() == 1
    assert AuditLogEntry.objects.filter(object_type="tenancy.ConsolidationUnit", object_id=str(top.pk)).exists()
    services.set_schedule(admin, request, top, None, None)
    assert not UnitSchedule.objects.filter(request=request).exists()


def test_open_after_deadline_and_other_group_refused(fx, period, tree):
    top, _ = tree
    request = start(fx, period)
    with pytest.raises(services.DataRequestError, match="opens_after_deadline"):
        services.set_schedule(fx.users["admin"], request, top, date(2027, 3, 1), date(2027, 2, 1))
    other = tenancy_services.create_unit(fx.users["other_admin"], fx.groups["othergroup"], "Elsewhere")
    with pytest.raises(services.DataRequestError, match="unit_other_group"):
        services.set_schedule(fx.users["admin"], request, other, None, date(2027, 2, 1))


@pytest.mark.parametrize("role", ["reviewer", "auditor", "manager_a", "user_a", "dual", "other_admin"])
def test_only_group_admin_sets_dates(fx, period, tree, role):
    top, _ = tree
    request = start(fx, period)
    with pytest.raises(AccessDenied):
        services.set_schedule(fx.users[role], request, top, None, date(2027, 2, 1))


def test_view_saves_only_for_admin_and_shows_on_entity_page(fx, period, tree, client_for):
    top, child = tree
    request = start(fx, period)
    url = reverse("datarequests:schedule_save", args=[fx.groups["northwind"].id])
    assert client_for(fx.users["user_a"]).post(url, {f"deadline-{top.id}": "2027-02-01"}).status_code in (403, 404)
    assert not UnitSchedule.objects.exists()
    client = client_for(fx.users["admin"])
    client.post(url, {f"opens-{top.id}": "2027-01-05", f"deadline-{top.id}": "2027-02-01"})
    assert UnitSchedule.objects.get(request=request).deadline == date(2027, 2, 1)
    client.post(url, {f"deadline-{top.id}": "not a date"})
    assert UnitSchedule.objects.get(request=request).deadline == date(2027, 2, 1)
    page = client.get(reverse("submissions:entity_detail", args=[fx.entities["A"].id]))
    assert b"1 Feb 2027" in page.content
