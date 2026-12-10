"""Number notation per user (SPEC 5.7). Values are always exact decimals inside the tool; only the text that a person
reads or types follows the notation the person chose. Outside a web request (services, tests, exports of record) the
plain notation is used: a point as decimal mark and no grouping."""

import re
from contextvars import ContextVar
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

NL = "nl"  # 1.234,56
EN = "en"  # 1,234.56
PLAIN = "plain"  # 1234.56
CHOICES = (NL, EN)
DEFAULT = NL
SEPARATORS = {NL: (".", ","), EN: (",", "."), PLAIN: ("", ".")}  # (grouping, decimal mark)
CSV_DELIMITER = {NL: ";", EN: ",", PLAIN: ","}

_style = ContextVar("number_style", default=PLAIN)


class NumberFormatError(ValueError):
    pass


def current() -> str:
    return _style.get()


def activate(style):
    """Use this notation in the current request. Returns a token for reset()."""
    return _style.set(style if style in SEPARATORS else DEFAULT)


def reset(token):
    _style.reset(token)


def _pattern(style):
    group, mark = SEPARATORS[style]
    whole = r"\d+" if not group else rf"(?:\d{{1,3}}(?:{re.escape(group)}\d{{3}})+|\d+)"
    return re.compile(rf"^-?{whole}(?:{re.escape(mark)}\d+)?$")


PATTERNS = {style: _pattern(style) for style in SEPARATORS}


def parse(text, style=None) -> Decimal | None:
    """Text in the given (or current) notation to an exact decimal. Empty text gives None. Text that does not fit the
    notation raises NumberFormatError: the tool never guesses which mark is meant."""
    if isinstance(text, Decimal):
        return text
    if isinstance(text, float):
        raise NumberFormatError("floats are not exact")
    style = style or current()
    s = str(text).strip().replace(" ", "").replace(" ", "").replace(" ", "")
    if s == "":
        return None
    if not PATTERNS[style].match(s):
        raise NumberFormatError(s)
    group, mark = SEPARATORS[style]
    if group:
        s = s.replace(group, "")
    try:
        return Decimal(s.replace(mark, "."))
    except InvalidOperation:  # pragma: no cover - the pattern only lets digits through
        raise NumberFormatError(s) from None


def format_number(value, places=None, style=None) -> str:
    """An exact decimal as text in the given (or current) notation. With places the value is rounded half up for
    display only; without places it is shown in full, without trailing zeros."""
    if value is None:
        return ""
    style = style or current()
    value = Decimal(value)
    if places is not None:
        value = value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
        text = f"{value:,f}" if style != PLAIN else f"{value:f}"
    else:
        value = value.normalize()
        if value == value.to_integral_value():
            value = value.quantize(Decimal(1))
        text = f"{value:,f}" if style != PLAIN else f"{value:f}"
    group, mark = SEPARATORS[style]
    return text.replace(",", "\0").replace(".", mark).replace("\0", group)


def example(style) -> str:
    return format_number(Decimal("1234.56"), 2, style)
