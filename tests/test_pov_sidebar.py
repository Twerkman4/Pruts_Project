"""The node in view (POV) and the menu per level (step 83, SPEC 8). The POV only changes what is shown: the server
keeps refusing every page and every choice the user may not have."""

import pytest
from django.urls import reverse

from tenancy import services
from tenancy.models import UnitProcess


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def structure(fx, group):
    """NL20 (DMA scope) > A; DE20 (DMA scope) > Plant (adds up only) > B."""
    admin = fx.users["admin"]
    services.update_group_settings(admin, group, code="NL10")
    nl20 = services.create_unit(admin, group, "Group NL Holdco", code="NL20", process=UnitProcess.DMA_SCOPE)
    de20 = services.create_unit(admin, group, "Group DE Holdco", code="DE20", process=UnitProcess.DMA_SCOPE)
    plant = services.create_unit(admin, group, "Plant", de20)
    services.update_entity(admin, fx.entities["A"], code="NL01", unit=nl20)
    services.update_entity(admin, fx.entities["B"], code="DE21", unit=plant)
    return nl20, de20, plant


def _nav(page):
    start = page.index('class="sidenav"')
    return page[start:page.index("</nav>", start)]


def _page(client, url):
    response = client.get(url)
    assert response.status_code == 200
    return response.content.decode()


def test_group_menu_lists_the_sub_holdings_and_shows_the_card(fx, client_for, structure):
    nav = _nav(_page(client_for(fx.users["admin"]), reverse("core:home")))
    assert "Sub-holdings" in nav and "NL20 Group NL Holdco (cons)" in nav and "DE20 Group DE Holdco (cons)" in nav
    assert "Group report" in nav and "Setup and scoping" in nav  # the group keeps its four phases
    assert "Plant" not in nav  # only the DMA scopes are listed


def test_no_sub_holding_block_without_a_dma_scope(fx, client_for):
    nav = _nav(_page(client_for(fx.users["admin"]), reverse("core:home")))
    assert "Sub-holdings" not in nav


def test_dma_scope_menu_shows_its_entities_only(fx, client_for, structure):
    nl20, _, _ = structure
    nav = _nav(_page(client_for(fx.users["admin"]), reverse("core:unit_overview", args=[nl20.id])))
    assert "DMA scope" in nav and "Double materiality" in nav and "Data request" in nav
    assert fx.entities["A"].name in nav and fx.entities["B"].name not in nav
    assert "Scoping and phase-ins" not in nav and "Review and approval" not in nav  # group report only
    assert "Up to" in nav


def test_plain_unit_has_no_dma_links(fx, client_for, structure):
    _, de20, plant = structure
    nav = _nav(_page(client_for(fx.users["admin"]), reverse("core:unit_overview", args=[plant.id])))
    assert "Adds up only" in nav and fx.entities["B"].name in nav
    assert "Double materiality" not in nav and "Data request" not in nav
    assert "Up to DE20 Group DE Holdco (cons)" in nav  # one level up


def test_entity_in_view_shows_only_that_entity_and_the_way_up(fx, client_for, structure):
    page = _page(client_for(fx.users["admin"]), reverse("submissions:entity_detail", args=[fx.entities["A"].id]))
    nav = _nav(page)
    assert fx.entities["A"].name in nav and fx.entities["B"].name not in nav
    assert "Setup and scoping" not in nav and "Detailed information only" in nav
    assert "Up to NL20 Group NL Holdco (cons)" in nav


def test_pov_choice_is_kept_for_group_pages(fx, client_for, group, structure):
    nl20, _, _ = structure
    client = client_for(fx.users["admin"])
    response = client.post(reverse("core:select_pov"), {"group": group.id, "node": f"u{nl20.id}"})
    assert response.status_code == 302 and response.url == reverse("core:unit_overview", args=[nl20.id])
    nav = _nav(_page(client, reverse("materiality:overview", args=[group.id])))  # a group page, menu stays at the node
    assert "DMA scope" in nav and "Scoping and phase-ins" not in nav
    client.post(reverse("core:select_pov"), {"group": group.id, "node": "g"})
    assert "Scoping and phase-ins" in _nav(_page(client, reverse("materiality:overview", args=[group.id])))


def test_choosing_an_entity_opens_its_page(fx, client_for, group, structure):
    response = client_for(fx.users["admin"]).post(reverse("core:select_pov"), {"group": group.id, "node": f"e{fx.entities['B'].id}"})
    assert response.url == reverse("submissions:entity_detail", args=[fx.entities["B"].id])


def test_the_top_bar_lists_the_tree_for_a_group_role(fx, client_for, structure):
    page = _page(client_for(fx.users["admin"]), reverse("core:home"))
    selector = page[page.index('class="menu pov"'):page.index("</details>", page.index('class="menu pov"'))]
    for text in ["NL10 ", "NL20 Group NL Holdco (cons)", "DE20 Group DE Holdco (cons)", "Plant (cons)", "NL01 ", "DE21 "]:
        assert text in selector, text


def test_entity_user_has_no_selector_and_sees_no_unit(fx, client_for, structure):
    nl20, _, _ = structure
    client = client_for(fx.users["user_a"])
    assert 'class="menu pov"' not in client.get(reverse("submissions:entity_detail", args=[fx.entities["A"].id])).content.decode()
    assert "Sub-holdings" not in client.get(reverse("submissions:entity_detail", args=[fx.entities["A"].id])).content.decode()
    assert client.get(reverse("core:unit_overview", args=[nl20.id])).status_code == 403


def test_entity_user_may_only_choose_an_own_entity(fx, client_for, group, structure):
    nl20, _, _ = structure
    client = client_for(fx.users["user_a"])
    own = client.post(reverse("core:select_pov"), {"group": group.id, "node": f"e{fx.entities['A'].id}"})
    assert own.status_code == 302
    for node in ["g", f"u{nl20.id}", f"e{fx.entities['B'].id}"]:
        assert client.post(reverse("core:select_pov"), {"group": group.id, "node": node}).status_code == 403, node
    assert client.session.get("pov", {}).get(str(group.id)) == f"e{fx.entities['A'].id}"  # the refused ones changed nothing


def test_manager_of_another_group_cannot_choose_or_open_nodes(fx, client_for, group, structure):
    nl20, _, _ = structure
    client = client_for(fx.users["other_admin"])
    assert client.post(reverse("core:select_pov"), {"group": group.id, "node": "g"}).status_code in (403, 404)
    assert client.get(reverse("core:unit_overview", args=[nl20.id])).status_code in (403, 404)


def test_a_node_of_another_group_is_not_found(fx, client_for, group, structure):
    other_entity = fx.entities["X"]
    response = client_for(fx.users["admin"]).post(reverse("core:select_pov"), {"group": group.id, "node": f"e{other_entity.id}"})
    assert response.status_code == 404
    assert client_for(fx.users["admin"]).post(reverse("core:select_pov"), {"group": group.id, "node": "zzz"}).status_code == 404


def test_reviewer_and_auditor_read_the_unit_page(fx, client_for, structure):
    nl20, _, _ = structure
    for key in ("reviewer", "auditor"):
        assert client_for(fx.users[key]).get(reverse("core:unit_overview", args=[nl20.id])).status_code == 200


def test_select_pov_needs_login_and_post(fx, client, client_for, group):
    assert client.post(reverse("core:select_pov"), {"group": group.id, "node": "g"}).status_code == 302
    assert client_for(fx.users["admin"]).get(reverse("core:select_pov")).status_code == 405


def test_unit_page_lists_sub_units_and_entities(fx, client_for, structure):
    _, de20, _ = structure
    page = _page(client_for(fx.users["admin"]), reverse("core:unit_overview", args=[de20.id]))
    page = page[page.index("<main"):]  # not the selector in the top bar
    assert "Plant (cons)" in page and fx.entities["B"].name in page and fx.entities["A"].name not in page
