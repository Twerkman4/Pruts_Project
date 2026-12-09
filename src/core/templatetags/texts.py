from django import template

from core.texts import t as get_text

register = template.Library()


@register.simple_tag(name="t")
def text_tag(key, **values):
    return get_text(key, **values)
