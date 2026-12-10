"""Number notation per user and pasting from Excel (SPEC 5.7, tasks/step-15-number-format-paste.md)."""

from decimal import Decimal

import pytest
from django.urls import reverse

from audit.models import AuditAction, AuditLogEntry
from core import numbers
from core.forms import NotationDecimalField
from datarequests import grid
from datarequests.models import Answer
from tests.test_calculations import answered, period, request_  # noqa: F401 (shared scenario fixtures)


# Parsing and showing -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text, style, expected", [
    ("1.234,56", "nl", "1234.56"), ("1234,56", "nl", "1234.56"), ("412.350", "nl", "412350"), ("0,312", "nl", "0.312"),
    (" 1 234,5 ", "nl", "1234.5"), ("1,234.56", "en", "1234.56"), ("1234.56", "en", "1234.56"), ("412,350", "en", "412350"),
    ("1234.56", "plain", "1234.56"), ("-5", "nl", "-5"),
])
def test_numbers_are_read_in_the_chosen_notation(text, style, expected):
    assert numbers.parse(text, style) == Decimal(expected)


@pytest.mark.parametrize("text, style", [
    ("12.5", "nl"), ("1.2345", "nl"), ("1,234.56", "nl"), ("12,5", "en"), ("1.234,56", "en"), ("1,23", "en"),
    ("1,234", "plain"), ("abc", "nl"), ("1e5", "nl"), ("1,2,3", "nl"),
])
def test_text_outside_the_notation_is_refused_and_not_guessed(text, style):
    with pytest.raises(numbers.NumberFormatError):
        numbers.parse(text, style)


def test_empty_is_none_and_floats_are_refused():
    assert numbers.parse("  ", "nl") is None
    with pytest.raises(numbers.NumberFormatError):
        numbers.parse(1.5, "nl")


@pytest.mark.parametrize("style, full, rounded", [
    ("nl", "1.234.567,5", "1.234.567,500"), ("en", "1,234,567.5", "1,234,567.500"), ("plain", "1234567.5", "1234567.500"),
])
def test_numbers_are_shown_in_the_chosen_notation(style, full, rounded):
    value = Decimal("1234567.500000")
    assert numbers.format_number(value, style=style) == full
    assert numbers.format_number(value, 3, style) == rounded
    assert numbers.parse(numbers.format_number(value, style=style), style) == value  # what is shown can be read back


def test_rounding_for_display_is_half_up_and_does_not_change_the_value():
    value = Decimal("0.0005")
    assert numbers.format_number(value, 3, "nl") == "0,001" and value == Decimal("0.0005")


def test_form_field_reads_the_current_notation():
    field = NotationDecimalField(max_digits=20, decimal_places=4, min_value=0)
    token = numbers.activate("nl")
    try:
        assert field.clean("1.250,5") == Decimal("1250.5")
        with pytest.raises(Exception):
            field.clean("1250.5")
        assert field.prepare_value(Decimal("1250.5")) == "1.250,5"
        assert 'type="text"' in field.widget.render("v", "1") and 'inputmode="decimal"' in field.widget.render("v", "1")
    finally:
        numbers.reset(token)


# User setting --------------------------------------------------------------------------------------------------------

def test_new_users_get_1_234_56(fx):
    assert all(u.number_format == "nl" for u in fx.users.values())


def test_user_changes_notation_and_it_is_logged(fx, client_for):
    user = fx.users["user_a"]
    response = client_for(user).post(reverse("accounts:number_format"), {"number_format": "en", "next": reverse("core:home")})
    assert response.status_code == 302 and response.url == reverse("core:home")
    user.refresh_from_db()
    assert user.number_format == "en"
    entry = AuditLogEntry.objects.filter(action=AuditAction.UPDATE, object_id=str(user.pk)).latest("id")
    assert entry.old_value == {"number_format": "nl"} and entry.new_value == {"number_format": "en"}


def test_unknown_notation_changes_nothing(fx, client_for):
    user = fx.users["user_a"]
    client_for(user).post(reverse("accounts:number_format"), {"number_format": "fr"})
    user.refresh_from_db()
    assert user.number_format == "nl"


def test_setting_does_not_redirect_to_another_site_and_needs_post(fx, client_for, client):
    response = client_for(fx.users["admin"]).post(reverse("accounts:number_format"), {"number_format": "en", "next": "https://evil.example/"})
    assert response.url == reverse("core:home")
    assert client_for(fx.users["admin"]).get(reverse("accounts:number_format")).status_code == 405
    assert client.post(reverse("accounts:number_format"), {"number_format": "en"}).status_code == 302  # to the login page


# Grid: notation and pasted blocks ------------------------------------------------------------------------------------

def _url(fx):
    return reverse("datarequests:topic", args=[fx.entities["A"].id, "E1"])


def _rows(answered, fx):  # noqa: F811
    return [r for s in grid.build(answered, fx.entities["A"], "E1") for r in s.rows]


def test_grid_shows_and_reads_the_notation_of_each_user(fx, client_for, answered):  # noqa: F811
    user = fx.users["user_a"]
    assert 'value="412.350"' in client_for(user).get(_url(fx)).content.decode()
    user.number_format = "en"
    user.save(update_fields=["number_format"])
    client = client_for(user)
    assert 'value="412,350"' in client.get(_url(fx)).content.decode()
    empty = next(r for r in _rows(answered, fx) if r.answer is None and r.has_value and r.question.kinds)
    assert client.post(_url(fx), {f"v-{empty.key}": "1,250.5", f"l-{empty.key}": "measured"}).status_code == 302
    assert Answer.objects.get(requested_question=empty.requested_question, kind=empty.kind, entity=fx.entities["A"]).value == Decimal("1250.5")


def test_pasted_block_in_the_wrong_notation_saves_nothing(fx, client_for, answered):  # noqa: F811
    rows = [r for r in _rows(answered, fx) if r.answer is None and r.has_value and r.question.kinds][:2]
    before = Answer.objects.count()
    data = {}
    for row, value in zip(rows, ["1.250,5", "12.5"]):  # the second cell uses a point: wrong for 1.234,56
        data.update({f"v-{row.key}": value, f"l-{row.key}": "measured"})
    response = client_for(fx.users["user_a"]).post(_url(fx), data)
    assert response.status_code == 200 and "in your number format" in response.content.decode()
    assert Answer.objects.count() == before


def test_grid_has_save_and_calculate_at_the_top_and_paste_help(fx, client_for, answered):  # noqa: F811
    page = client_for(fx.users["user_a"]).get(_url(fx)).content.decode()
    assert page.count('form="grid" name="action" value="save"') == 1
    assert page.count('form="grid" name="action" value="calculate"') == 1
    assert "data-paste" in page and "grid-paste.js" in page and "You can paste a block of cells from Excel" in page


def test_read_only_grid_has_no_paste(fx, client_for, answered):  # noqa: F811
    page = client_for(fx.users["reviewer"]).get(_url(fx)).content.decode()
    assert 'value="save"' not in page and "You can paste a block of cells" not in page
