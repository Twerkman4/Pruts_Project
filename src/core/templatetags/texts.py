from django import template

from core.texts import t as get_text

register = template.Library()


@register.simple_tag(name="t")
def text_tag(key, **values):
    return get_text(key, **values)


@register.filter(name="num")
def number_filter(value, places=None):
    """A number in the notation of the user (SPEC 5.7): {{ value|num }} or {{ value|num:2 }}."""
    from decimal import Decimal, InvalidOperation

    from core.numbers import format_number

    if value is None or value == "":
        return ""
    try:
        return format_number(Decimal(str(value)), None if places in (None, "") else int(places))
    except (InvalidOperation, ValueError):
        return value
