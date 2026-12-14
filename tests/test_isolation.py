"""A user of entity A gets a refusal (HTTP 403, not empty data) for every read and write on entity B."""

import pytest
from django.urls import reverse

from datarequests.models import Site
from submissions.services import submit_entity



def _tour_done(user):
    """The start page sends a new entity user to the tour first (step 50); these tests look at the start page itself."""
    from django.utils import timezone

    user.tour_done_at = timezone.now()
    user.save(update_fields=["tour_done_at"])

def entity_requests(entity_id):
    return [
        ("get", reverse("submissions:entity_detail", args=[entity_id]), {}),
        ("post", reverse("datarequests:site_add", args=[entity_id]), {"name": "Plant X", "site_type": "office", "country": "NL"}),
        ("post", reverse("submissions:submit", args=[entity_id, "E1"]), {}),
        ("post", reverse("submissions:reopen", args=[entity_id, "E1"]), {"reason": "test"}),
    ]


def group_requests(group_id, entity_id, user_id, period_id, assignment_id):
    return [
        ("get", reverse("tenancy:entity_list", args=[group_id]), {}),
        ("post", reverse("tenancy:entity_list", args=[group_id]), {"name": "X", "country": "NL", "local_currency": "EUR"}),
        ("get", reverse("tenancy:entity_edit", args=[group_id, entity_id]), {}),
        ("post", reverse("tenancy:entity_edit", args=[group_id, entity_id]), {"name": "X", "country": "NL", "local_currency": "EUR"}),
        ("get", reverse("tenancy:user_list", args=[group_id]), {}),
        ("post", reverse("tenancy:user_list", args=[group_id]), {"email": "new@x.example", "full_name": "New"}),
        ("get", reverse("tenancy:user_detail", args=[group_id, user_id]), {}),
        ("post", reverse("tenancy:user_detail", args=[group_id, user_id]), {"role": "group_admin"}),
        ("post", reverse("tenancy:user_reset_password", args=[group_id, user_id]), {}),
        ("post", reverse("tenancy:user_reset_two_factor", args=[group_id, user_id]), {}),
        ("post", reverse("tenancy:role_remove", args=[group_id, assignment_id]), {}),
        ("get", reverse("tenancy:period_list", args=[group_id]), {}),
        ("post", reverse("tenancy:period_list", args=[group_id]), {"name": "P", "start_date": "2027-01-01", "end_date": "2027-12-31", "esrs_version": "x"}),
        ("post", reverse("tenancy:period_status", args=[group_id, period_id]), {"status": "closed"}),
        ("get", reverse("audit:audit_log", args=[group_id]), {}),
    ]


@pytest.mark.parametrize("index", range(4))
def test_entity_user_a_refused_on_entity_b(fx, client_for, index):
    method, url, data = entity_requests(fx.entities["B"].id)[index]
    response = getattr(client_for(fx.users["user_a"]), method)(url, data)
    assert response.status_code == 403


@pytest.mark.parametrize("index", range(4))
def test_entity_manager_a_refused_on_entity_b(fx, client_for, index):
    method, url, data = entity_requests(fx.entities["B"].id)[index]
    response = getattr(client_for(fx.users["manager_a"]), method)(url, data)
    assert response.status_code == 403


def test_reopen_by_entity_a_refused_on_submitted_entity_b(fx, client_for):
    submit_entity(fx.users["manager_b"], fx.entities["B"], "E1")
    url = reverse("submissions:reopen", args=[fx.entities["B"].id, "E1"])
    assert client_for(fx.users["manager_a"]).post(url, {"reason": "x"}).status_code == 403


def test_no_data_of_entity_b_is_changed(fx, client_for):
    client = client_for(fx.users["user_a"])
    client.post(reverse("datarequests:site_add", args=[fx.entities["B"].id]), {"name": "Plant X", "site_type": "office", "country": "NL"})
    assert not Site.objects.filter(entity=fx.entities["B"]).exists()


def test_entity_page_of_b_does_not_show_in_a_users_home(fx, client_for):
    _tour_done(fx.users["user_a"])
    response = client_for(fx.users["user_a"]).get(reverse("core:home"))
    assert fx.entities["A"].name in response.content.decode()
    assert fx.entities["B"].name not in response.content.decode()


def _group_cases(fx):
    group = fx.groups["northwind"]
    assignment = fx.users["user_b"].role_assignments.first()
    return group_requests(group.id, fx.entities["B"].id, fx.users["user_b"].id, fx.periods[("northwind", "fy2026")].id, assignment.id)


@pytest.mark.parametrize("role", ["user_a", "manager_a", "reviewer"])
@pytest.mark.parametrize("index", range(14))
def test_non_admins_refused_on_group_admin_screens(fx, client_for, role, index):
    method, url, data = _group_cases(fx)[index]
    response = getattr(client_for(fx.users[role]), method)(url, data)
    assert response.status_code == 403


@pytest.mark.parametrize("role", ["user_a", "manager_a", "reviewer"])
def test_audit_log_refused_for_entity_roles_and_reviewer(fx, client_for, role):
    method, url, data = _group_cases(fx)[14]
    assert client_for(fx.users[role]).get(url).status_code == 403


@pytest.mark.parametrize("index", range(15))
def test_other_tenant_admin_refused_on_all_group_screens(fx, client_for, index):
    method, url, data = _group_cases(fx)[index]
    response = getattr(client_for(fx.users["other_admin"]), method)(url, data)
    assert response.status_code in (403, 404)


@pytest.mark.parametrize("index", range(4))
def test_other_tenant_admin_refused_on_entity(fx, client_for, index):
    method, url, data = entity_requests(fx.entities["A"].id)[index]
    response = getattr(client_for(fx.users["other_admin"]), method)(url, data)
    assert response.status_code in (403, 404)


def test_group_admin_of_other_tenant_cannot_manage_northwind_user(fx, client_for):
    other_group = fx.groups["othergroup"]
    url = reverse("tenancy:user_reset_password", args=[other_group.id, fx.users["user_a"].id])
    assert client_for(fx.users["other_admin"]).post(url).status_code == 404
