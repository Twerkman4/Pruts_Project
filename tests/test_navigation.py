"""Menu in the order of the simplified ESRS and the 'show entities' choice for group roles (SPEC 8, step 11)."""

import pytest
from django.urls import reverse

from audit.models import AuditLogEntry



def _tour_done(user):
    """The start page sends a new entity user to the tour first (step 50); these tests look at the start page itself."""
    from django.utils import timezone

    user.tour_done_at = timezone.now()
    user.save(update_fields=["tour_done_at"])

def _menu(page):
    start = page.index('class="sidenav"')
    return page[start:page.index("</nav>", start)]


def test_menu_is_four_phases_in_order(fx, client_for):
    menu = _menu(client_for(fx.users["admin"]).get(reverse("core:home")).content.decode())
    order = ["Setup and scoping", "Double materiality (IRO-1)", "Scoping and phase-ins", "Data request",
             "General disclosures (ESRS 2)", "Disclosures BP-1, GOV and IRO", "Topical standards", "Disclosures E1-1 to E1-6",
             "Energy and emissions (E1-7, E1-8)", "Scope 3 amounts", "ESRS E2 Pollution", "ESRS E3 Water",
             "ESRS E4 Biodiversity and ecosystems", "ESRS E5 Resource use and circular economy", "ESRS S1 Own workforce",
             "ESRS S2 Workers in the value chain", "ESRS S3 Affected communities", "ESRS S4 Consumers and end-users",
             "ESRS G1 Business conduct", "Review and approval"]
    positions = [menu.index(text) for text in order]
    assert positions == sorted(positions)
    assert "data-nav-collapse" in menu  # the sidebar can be collapsed to its codes


def test_steps_wait_for_the_dma_and_topics_have_no_repeated_datapoint_links(fx, client_for):
    client = client_for(fx.users["admin"])
    group = fx.groups["northwind"]
    menu = _menu(client.get(reverse("core:home")).content.decode())
    assert "Datapoints and phase-in" not in menu  # one scoping page instead (1.3)
    assert 'title="Available after the double materiality assessment is approved"' in menu
    page = client.get(reverse("esrs:overview", args=[group.id])).content.decode()  # the datapoints of every topic stay reachable
    for code in ["ESRS2", "E1", "E2", "E3", "E4", "E5", "S1", "S2", "S3", "S4", "G1"]:
        assert f'href="{reverse("esrs:topic", args=[group.id, code])}"' in page, code


@pytest.mark.parametrize("role", ["admin", "reviewer", "auditor"])
def test_group_roles_do_not_see_entities_until_they_choose(fx, client_for, role):
    user = fx.users[role]
    client = client_for(user)
    names = [e.name for e in fx.entities.values() if e.group == fx.groups["northwind"]]
    menu = _menu(client.get(reverse("core:home")).content.decode())
    assert not any(n in menu for n in names) and "Show" in menu
    response = client.post(reverse("accounts:toggle_entities"), {"next": reverse("core:home")})
    assert response.status_code == 302 and response.url == reverse("core:home")
    menu = _menu(client.get(reverse("core:home")).content.decode())
    assert all(n in menu for n in names) and "Hide" in menu
    assert AuditLogEntry.objects.filter(object_type="accounts.User", object_id=str(user.pk)).exists()


def test_entity_users_always_see_only_their_own_entity(fx, client_for):
    _tour_done(fx.users["user_a"])
    menu = _menu(client_for(fx.users["user_a"]).get(reverse("core:home")).content.decode())
    assert fx.entities["A"].name in menu and fx.entities["B"].name not in menu
    assert "Show" not in menu


def test_open_entity_is_in_the_menu_even_when_hidden(fx, client_for):
    page = client_for(fx.users["admin"]).get(reverse("submissions:entity_detail", args=[fx.entities["B"].id])).content.decode()
    menu = _menu(page)
    assert fx.entities["B"].name in menu and fx.entities["A"].name not in menu


def test_toggle_does_not_redirect_to_another_site(fx, client_for):
    response = client_for(fx.users["admin"]).post(reverse("accounts:toggle_entities"), {"next": "https://evil.example/"})
    assert response.url == reverse("core:home")


def test_toggle_needs_login_and_post(fx, client):
    assert client.post(reverse("accounts:toggle_entities")).status_code == 302  # to the login page
    fx.users["admin"].refresh_from_db()
    assert fx.users["admin"].show_entities is False
