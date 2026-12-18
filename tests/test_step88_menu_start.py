"""Step 88: menu link to the DMA of an entity with its own DMA, and the start page of a sub-holding."""

import pytest
from django.urls import reverse

from tenancy import services as tenancy_services
from tenancy.models import UnitProcess


@pytest.fixture
def setup(fx):
    admin = fx.users["admin"]
    group = fx.groups["northwind"]
    unit = tenancy_services.create_unit(admin, group, "Group NL Holdco", code="NL20", process=UnitProcess.DMA_SCOPE)
    tenancy_services.update_entity(admin, fx.entities["A"], unit=unit)
    return unit


def test_unit_start_page_shows_status(fx, setup, client_for):
    page = client_for(fx.users["admin"]).get(reverse("core:unit_overview", args=[setup.id]))
    assert page.status_code == 200
    assert b"Where this sub-holding stands" in page.content
    assert b"Not started" in page.content


def test_unit_start_page_is_not_open_to_entity_users(fx, setup, client_for):
    assert client_for(fx.users["user_a"]).get(reverse("core:unit_overview", args=[setup.id])).status_code in (403, 404)


def test_entity_menu_links_to_own_dma_only(fx, setup, client_for):
    admin = fx.users["admin"]
    url = reverse("submissions:entity_detail", args=[fx.entities["A"].id])
    client = client_for(admin)
    assert b"DMA of this entity" not in client.get(url).content
    tenancy_services.update_entity(admin, fx.entities["A"], own_dma=True)
    page = client.get(url)
    assert b"DMA of this entity" in page.content
    assert reverse("materiality:overview_entity", args=[fx.groups["northwind"].id, fx.entities["A"].id]).encode() in page.content
    assert b"DMA of this entity" not in client_for(fx.users["user_a"]).get(url).content
