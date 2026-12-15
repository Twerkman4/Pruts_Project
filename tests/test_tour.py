"""Tour for new entity users (SPEC 8, tasks/step-50-tour-for-new-entity-users.md)."""

import pytest
from django.urls import reverse

from accounts import tour
from audit.models import AuditLogEntry
from core.texts import load_texts
from django.conf import settings


def _tour_entries(user):
    return [e for e in AuditLogEntry.objects.filter(actor=user) if e.new_value and "tour_done_at" in e.new_value]


@pytest.mark.parametrize("key", ["manager_a", "user_a", "dual"])
def test_entity_roles_get_the_tour_once(fx, client_for, key):
    user = fx.users[key]
    client = client_for(user)
    assert client.get(reverse("core:home")).url == reverse("accounts:tour")
    client.post(reverse("accounts:tour_done"), {"outcome": "finished"})
    user.refresh_from_db()
    assert user.tour_done_at is not None
    assert client.get(reverse("core:home")).status_code == 200


@pytest.mark.parametrize("key", ["admin", "reviewer", "auditor"])
def test_group_roles_do_not_get_the_tour_automatically(fx, client_for, key):
    client = client_for(fx.users[key])
    assert client.get(reverse("core:home")).status_code == 200
    # They can still open it with the Tour link in the top bar (cards: no data request in the fixture yet).
    page = client.get(reverse("accounts:tour"))
    assert page.status_code == 200
    assert f'href="{reverse("accounts:tour")}"' in client.get(reverse("core:home")).content.decode()


def test_tour_needs_login_and_finished_security_steps(fx, client):
    assert client.get(reverse("accounts:tour")).status_code == 302
    user = fx.users["user_a"]
    user.must_change_password = True
    user.save()
    client.force_login(user)
    assert client.get(reverse("accounts:tour")).url == reverse("accounts:password_change")


def test_skip_is_stored_and_logged(fx, client_for):
    user = fx.users["user_a"]
    client = client_for(user)
    response = client.post(reverse("accounts:tour_done"), {"outcome": "skipped"})
    assert response.url == reverse("core:home")
    user.refresh_from_db()
    assert user.tour_done_at is not None
    [entry] = _tour_entries(user)
    assert entry.old_value == {"tour_done_at": None}
    assert entry.new_value["tour_outcome"] == "skipped"


def test_finish_is_logged_once_and_reopening_changes_nothing(fx, client_for):
    user = fx.users["manager_a"]
    client = client_for(user)
    client.post(reverse("accounts:tour_done"), {"outcome": "finished"})
    user.refresh_from_db()
    first = user.tour_done_at
    for number in range(1, tour.card_count() + 1):
        assert client.get(reverse("accounts:tour"), {"cards": 1, "card": number}).status_code == 200
    client.post(reverse("accounts:tour_done"), {"outcome": "finished"})
    user.refresh_from_db()
    assert user.tour_done_at == first
    [entry] = _tour_entries(user)
    assert entry.new_value["tour_outcome"] == "finished"


def test_unknown_outcome_counts_as_skipped(fx, client_for):
    user = fx.users["user_a"]
    client_for(user).post(reverse("accounts:tour_done"), {"outcome": "anything"})
    [entry] = _tour_entries(user)
    assert entry.new_value["tour_outcome"] == "skipped"


def test_tour_done_only_by_post(fx, client_for):
    client = client_for(fx.users["user_a"])
    assert client.get(reverse("accounts:tour_done")).status_code == 405
    fx.users["user_a"].refresh_from_db()
    assert fx.users["user_a"].tour_done_at is None


def test_cards_navigation_and_out_of_range(fx, client_for):
    texts = load_texts(settings.TEXTS_LANGUAGE)
    client = client_for(fx.users["user_a"])
    first = client.get(reverse("accounts:tour")).content.decode()
    assert texts["tour.step.progress.title"] in first
    assert texts["tour.back"] not in first and texts["tour.next"] in first and texts["tour.skip"] in first
    last = client.get(reverse("accounts:tour"), {"card": 5}).content.decode()
    assert texts["tour.finish"] in last and texts["tour.next"] not in last and texts["tour.back"] in last
    assert texts["tour.step.progress.title"] in client.get(reverse("accounts:tour"), {"card": "0"}).content.decode()
    assert texts["tour.step.save_user.title"] in client.get(reverse("accounts:tour"), {"card": "99"}).content.decode()
    assert texts["tour.step.progress.title"] in client.get(reverse("accounts:tour"), {"card": "abc"}).content.decode()


def test_last_card_matches_the_role(fx, client_for):
    texts = load_texts(settings.TEXTS_LANGUAGE)
    manager = client_for(fx.users["manager_a"]).get(reverse("accounts:tour"), {"card": 5}).content.decode()
    user = client_for(fx.users["user_a"]).get(reverse("accounts:tour"), {"card": 5}).content.decode()
    assert texts["tour.step.save_manager.title"] in manager and texts["tour.step.save_user.title"] not in manager
    assert texts["tour.step.save_user.title"] in user and texts["tour.step.save_manager.title"] not in user


def test_tour_shows_no_data_of_another_entity(fx, client_for):
    client = client_for(fx.users["user_a"])
    for number in range(1, tour.card_count() + 1):
        content = client.get(reverse("accounts:tour"), {"cards": 1, "card": number}).content.decode()
        assert fx.entities["B"].name not in content and fx.entities["X"].name not in content


def test_every_card_has_texts_for_both_roles():
    texts = load_texts(settings.TEXTS_LANGUAGE)
    for number in range(1, tour.card_count() + 1):
        for manager in (True, False):
            keys = tour.card_keys(number, manager)
            assert texts[keys["title"]] and texts[keys["body"]]
