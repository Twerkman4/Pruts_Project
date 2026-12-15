"""The group admin can manage entities, users, roles and periods through the screens."""

from django.urls import reverse

from accounts.models import RoleAssignment, User
from tenancy.models import Entity, ReportingPeriod


def test_admin_creates_entity_user_role_period(fx, client_for):
    client, group = client_for(fx.users["admin"]), fx.groups["northwind"]

    r = client.post(reverse("tenancy:entity_list", args=[group.id]), {"name": "Northwind Castings", "country": "NL", "local_currency": "EUR", "is_active": "on"})
    assert r.status_code == 302
    entity = Entity.objects.get(name="Northwind Castings")
    assert entity.ownership_share == 100

    r = client.post(reverse("tenancy:user_list", args=[group.id]), {"email": "Castings.User@northwind.example", "full_name": "Cas User"})
    assert r.status_code == 200 and "Temporary password" in r.content.decode()
    user = User.objects.get(email="castings.user@northwind.example")
    assert user.must_change_password

    r = client.post(reverse("tenancy:user_detail", args=[group.id, user.id]), {"role": "entity_user", "entity": entity.id})
    assert r.status_code == 302
    assert RoleAssignment.objects.filter(user=user, entity=entity, role="entity_user").exists()

    r = client.post(reverse("tenancy:period_list", args=[group.id]), {"name": "FY2027", "start_date": "2027-01-01", "end_date": "2027-12-31", "esrs_version": "Delegated Regulation (EU) 2026/1563"})
    assert r.status_code == 302
    period = ReportingPeriod.objects.get(name="FY2027")
    assert period.status == "draft"


def test_at_most_two_open_periods(fx, client_for):
    """Step 66: a second period may be open; a third one is refused (tests/test_step66_two_open_periods.py)."""
    client, group = client_for(fx.users["admin"]), fx.groups["northwind"]
    for name, year in [("FY2027", 2027), ("FY2028", 2028)]:
        client.post(reverse("tenancy:period_list", args=[group.id]), {"name": name, "start_date": f"{year}-01-01", "end_date": f"{year}-12-31", "esrs_version": "x"})
    for name in ["FY2027", "FY2028"]:
        client.post(reverse("tenancy:period_status", args=[group.id, ReportingPeriod.objects.get(name=name).id]), {"status": "open"})
    assert ReportingPeriod.objects.get(name="FY2027").status == "open"
    assert ReportingPeriod.objects.get(name="FY2028").status == "draft"


def test_entity_role_without_entity_is_refused(fx, client_for):
    client, group = client_for(fx.users["admin"]), fx.groups["northwind"]
    target = fx.users["reviewer"]
    client.post(reverse("tenancy:user_detail", args=[group.id, target.id]), {"role": "entity_user"})
    assert not RoleAssignment.objects.filter(user=target, role="entity_user").exists()


def test_all_screens_render_for_their_roles(fx, client_for):
    group = fx.groups["northwind"]
    admin = client_for(fx.users["admin"])
    for url in [
        reverse("core:home"),
        reverse("tenancy:entity_list", args=[group.id]),
        reverse("tenancy:entity_edit", args=[group.id, fx.entities["A"].id]),
        reverse("tenancy:user_list", args=[group.id]),
        reverse("tenancy:user_detail", args=[group.id, fx.users["user_a"].id]),
        reverse("tenancy:period_list", args=[group.id]),
        reverse("audit:audit_log", args=[group.id]),
        reverse("submissions:entity_detail", args=[fx.entities["A"].id]),
    ]:
        assert admin.get(url).status_code == 200, url
    manager = client_for(fx.users["manager_a"])
    page = manager.get(reverse("submissions:entity_detail", args=[fx.entities["A"].id])).content.decode()
    # Without a data request there are no themes to submit (step 32: submit per theme)
    assert "The group has not started the data request yet." in page and "Submit E1" not in page
