"""Fixes from the load test (SPEC 8: at least 50 concurrent users; docs/load-test.md).

- Pages read the group's start questions and the DMA scope once, not once per question or sub-topic.
- The request cache lives for one web request and is cleared by any change to a disclosure section.
- Saving an answer and the calculation run cannot deadlock, and an answer cannot disappear under a running calculation.
"""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from calculations import services as calc
from core import request_cache
from datarequests import services as dr
from datarequests.conditions import NON_EMPLOYEES, _holds
from disclosures.models import DisclosureSection
from materiality.services import scope_covers, scope_entity_ids
from tests.test_datarequests import DEADLINE, approved_dma

# Every sub-topic that gives entity questions: many questions, kinds and conditions on one page.
MATERIAL = ("E1.1", "E1.3", "E2.4", "E3.1", "E5.1", "E5.3", "S1.1", "S1.3", "G1.1", "G1.3")


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def request_(fx, period):
    approved_dma(fx, period, MATERIAL)
    return dr.start_request(fx.users["admin"], fx.groups["northwind"], period, DEADLINE)


@pytest.fixture
def site(fx, request_):
    return dr.add_site(fx.users["user_a"], fx.entities["A"], "Plant A1", "production", "NL")


# Number of database reads per page ---------------------------------------------------------------
# Limits a little above today's count. Before the fix the entity page needed about 345 reads with 25 entities.

@pytest.mark.parametrize("name, limit", [("entity", 120), ("grid_e1", 80), ("grid_s1", 80)])
def test_entity_pages_stay_under_a_read_limit(fx, client_for, request_, site, name, limit, django_assert_max_num_queries):
    entity = fx.entities["A"]
    url = {"entity": f"/entities/{entity.id}/", "grid_e1": f"/data-request/entity/{entity.id}/topic/E1/",
           "grid_s1": f"/data-request/entity/{entity.id}/topic/S1/"}[name]
    client = client_for(fx.users["manager_a"])
    client.get(url)  # first visit fills session and menu choices
    with django_assert_max_num_queries(limit):
        assert client.get(url).status_code == 200


def test_reads_do_not_grow_with_the_number_of_material_sub_topics(fx, client_for, request_, site):
    """The DMA scope of the default choice (all entities) needs no database read per sub-topic."""
    entity = fx.entities["A"]
    with CaptureQueriesContext(connection) as queries:
        dr.codes_for_entity(request_, entity)
    assert len(queries) == 0


# Same answers as before ---------------------------------------------------------------------------

def test_scope_covers_gives_the_same_answer_as_scope_entity_ids(fx, request_):
    group = fx.groups["northwind"]
    a, b = fx.entities["A"], fx.entities["B"]
    for scope in [None, {"all": True}, {"all": False, "units": [], "entities": [a.id]}]:
        ids = scope_entity_ids(group, scope)
        assert scope_covers(group.id, scope, a) == (a.id in ids)
        assert scope_covers(group.id, scope, b) == (b.id in ids)
    assert not scope_covers(group.id + 999, None, a)  # an entity of another group is never covered


# Request cache ------------------------------------------------------------------------------------

def test_no_cache_outside_a_web_request(db):
    calls = []
    request_cache.get_or_set("k", lambda: calls.append(1))
    request_cache.get_or_set("k", lambda: calls.append(1))
    assert len(calls) == 2


def test_cache_inside_a_request_and_cleared_by_a_section_change(fx, request_, period):
    token = request_cache._store.set({})
    try:
        with CaptureQueriesContext(connection) as first:
            before = _holds(NON_EMPLOYEES, request_)
        with CaptureQueriesContext(connection) as second:
            assert _holds(NON_EMPLOYEES, request_) == before
        assert len(first) == 1 and len(second) == 0
        # The group switches non-employees on: the next read in the same request sees it.
        section = DisclosureSection.objects.create(group=fx.groups["northwind"], period=period, topic_code="S1",
                                                   reference_sha256="0" * 64, non_employees_material=True)
        assert _holds(NON_EMPLOYEES, request_) is True
        section.non_employees_material = False
        section.save()
        assert _holds(NON_EMPLOYEES, request_) is False
    finally:
        request_cache._store.reset(token)


def test_each_request_starts_with_an_empty_cache():
    seen = []

    def view(request):
        seen.append(request_cache.get_or_set("k", lambda: object()))

    middleware = request_cache.RequestCacheMiddleware(view)
    middleware(None)
    middleware(None)
    assert seen[0] is not seen[1]
    assert request_cache._store.get() is None


# Saving and calculating at the same time --------------------------------------------------------

def test_saving_an_answer_does_not_block_the_key_check_of_a_calculation(fx, request_, site):
    """FOR NO KEY UPDATE lets a running calculation check its foreign key to the answer (FOR KEY SHARE)."""
    rq = request_.requested_questions.get(question__key="E1_1")
    with CaptureQueriesContext(connection) as queries:
        dr.save_answer(fx.users["user_a"], fx.entities["A"], rq, site=site, value="100")
    locks = [q["sql"] for q in queries if "FOR " in q["sql"] and "datarequests_answer" in q["sql"]]
    assert locks and all("FOR NO KEY UPDATE" in sql for sql in locks)


def test_calculation_takes_the_audit_lock_before_it_reads_answers(fx, request_, site):
    rq = request_.requested_questions.get(question__key="E1_1")
    dr.save_answer(fx.users["user_a"], fx.entities["A"], rq, site=site, value="100")
    with CaptureQueriesContext(connection) as queries:
        calc.run_calculation(fx.users["admin"], fx.groups["northwind"])
    sqls = [q["sql"] for q in queries]
    first_lock = next(i for i, sql in enumerate(sqls) if "pg_advisory_xact_lock" in sql)
    first_answer_read = next(i for i, sql in enumerate(sqls) if 'FROM "datarequests_answer"' in sql)
    assert first_lock < first_answer_read


def test_saving_an_answer_takes_the_audit_lock_before_it_reads_the_cell(fx, request_, site):
    """Two users who fill the same empty cell at the same time save one after the other: no duplicate, no error."""
    rq = request_.requested_questions.get(question__key="E1_1")
    with CaptureQueriesContext(connection) as queries:
        dr.save_answer(fx.users["user_a"], fx.entities["A"], rq, site=site, value="100")
    sqls = [q["sql"] for q in queries]
    first_lock = next(i for i, sql in enumerate(sqls) if "pg_advisory_xact_lock" in sql)
    first_cell_read = next(i for i, sql in enumerate(sqls) if 'FROM "datarequests_answer"' in sql)
    assert first_lock < first_cell_read



def test_progress_matrix_reuses_the_status_it_already_has(fx, request_, site):
    """The lifecycle on the progress matrix uses the statuses of the row instead of building them again."""
    from core.status import entity_lifecycle

    entity, period = fx.entities["A"], request_.period
    statuses = dr.entity_status(request_, entity)
    assert dr.is_complete(request_, entity, statuses) == dr.is_complete(request_, entity)
    assert entity_lifecycle(entity, period, statuses) == entity_lifecycle(entity, period)
    with CaptureQueriesContext(connection) as queries:
        dr.is_complete(request_, entity, statuses)
    assert len(queries) == 0
