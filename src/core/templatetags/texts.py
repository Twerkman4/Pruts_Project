from django import template

from core.texts import t as get_text

register = template.Library()


@register.simple_tag(name="t")
def text_tag(key, **values):
    return get_text(key, **values)


@register.filter(name="has_text")
def has_text_filter(key):
    """True when the language file has this key: optional texts, such as an instruction line per grid group (step 68)."""
    from django.conf import settings

    from core.texts import load_texts

    return key in load_texts(settings.TEXTS_LANGUAGE)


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


@register.filter(name="badge_class")
def badge_class_filter(status, kind=""):
    """The badge colour of a status (core.status.BADGE): {{ status|badge_class }} or {{ status|badge_class:"period" }}."""
    from core.status import badge_class

    return badge_class(status, kind)


@register.filter(name="kind_label")
def kind_label_filter(kind):
    """The text of a kind, also of a combined kind (datarequests.kinds): {{ row.kind|kind_label }}."""
    from datarequests.kinds import label

    return label(kind)


@register.filter(name="get_item")
def get_item_filter(mapping, key):
    """A value of a dict by a key held in a variable: {{ totals|get_item:metric }}."""
    return mapping.get(key) if mapping else None


@register.filter(name="legal")
def legal_filter(text):
    """Official ESRS paragraph text with its points (a), (b) and sub-points (i), (ii) on their own lines (step 62)."""
    from core.legal_text import to_html

    return to_html(text)


@register.filter(name="country_name")
def country_name_filter(code):
    """The English ISO 3166-1 name of a two-letter country code: {{ site.country|country_name }} (step 63)."""
    from core.choices import country_name

    return country_name(code)
