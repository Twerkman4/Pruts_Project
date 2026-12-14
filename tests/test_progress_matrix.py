"""Progress matrix for the group (SPEC 5.3, tasks/step-36-progress-matrix.md)."""

import pytest
from django.urls import reverse

from datarequests.services import entity_status
from submissions import services as sub
from submissions.models import EntitySubmission, SubmissionStatus
from tenancy import services as tenancy_services
from tests.test_calculations import answered, period, request_  # noqa: F401 (shared scenario fixtures)


def _url(fx, query=""):
    return reverse("datarequests:overview", args=[fx.groups["northwind"].id]) + query


def _cell(page, entity, theme):
    """The matrix cell of an entity and theme: the link to its grid."""
    href = reverse("datarequests:topic", args=[entity.id, theme])
    start = page.index(f'href="{href}"')
    return page[start:page.index("</a>", start)]


def test_matrix_cells_match_the_start_page(fx, client_for, answered):
    page = client_for(fx.users["admin"]).get(_url(fx)).content.decode()
    for key in ["A", "B"]:
        entity = fx.entities[key]
        for p in sub.progress(answered, entity, answered.period, entity_status(answered, entity)):
            cell = _cell(page, entity, p.theme)
            assert (f"{p.open} open" in cell) if not p.complete else ("Complete" in cell), (key, p.theme)


def test_submitted_theme_shows_submitted(fx, client_for, answered):
    EntitySubmission.objects.create(entity=fx.entities["A"], theme="E1", period=answered.period, status=SubmissionStatus.SUBMITTED)
    page = client_for(fx.users["reviewer"]).get(_url(fx)).content.decode()
    assert "Submitted" in _cell(page, fx.entities["A"], "E1")
    assert "Submitted" not in _cell(page, fx.entities["B"], "E1")


def test_filter_by_sub_consolidation(fx, client_for, answered):
    admin = fx.users["admin"]
    unit = tenancy_services.create_unit(admin, fx.groups["northwind"], "Manufacturing")
    child = tenancy_services.create_unit(admin, fx.groups["northwind"], "Germany", unit)
    tenancy_services.update_entity(admin, fx.entities["B"], unit=child)
    page = client_for(admin).get(_url(fx, f"?unit={unit.id}")).content.decode()
    matrix = page[page.index('class="matrix"'):page.index("</table>", page.index('class="matrix"'))]
    assert fx.entities["B"].name in matrix and fx.entities["A"].name not in matrix
    full = client_for(admin).get(_url(fx)).content.decode()
    assert "days left" in full or "days late" in full or "deadline is today" in full


@pytest.mark.parametrize("role", ["user_a", "manager_a", "other_admin"])
def test_entity_users_do_not_see_the_matrix(fx, client_for, answered, role):
    assert client_for(fx.users[role]).get(_url(fx)).status_code in (403, 404)
