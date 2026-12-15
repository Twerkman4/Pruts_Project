"""Until which financial year a phase-in applies (SPEC 5.6, step 60). Deterministic code.

The catalogue gives the phase-in of a datapoint as text from the EFRAG list, for example "prior to FY 2027" or
"first two FY of reporting". The tool reads only these two patterns. A relative phase-in ("first two FY of reporting")
needs the first financial year that the group reports under the ESRS; the group admin gives it next to the phase-in
column. When a text has another pattern, or names more than one year (for example qualitative and quantitative
information with different periods), the tool shows the text only and does not decide.
"""

import re
from dataclasses import dataclass

_PRIOR = re.compile(r"prior to FY (\d{4})", re.IGNORECASE)
_FIRST = re.compile(r"first (?:(one|two|three|four|five) )?FY of reporting", re.IGNORECASE)
_WORDS = {None: 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}


@dataclass(frozen=True)
class Until:
    last_year: int | None  # the last financial year in which the phase-in applies; None when the tool cannot tell
    partial: bool  # the phase-in covers only a part of the datapoint ("For non-employees: ...")
    needs_first_year: bool  # a relative phase-in, and the first reporting year is not given yet


def until(text: str, first_reporting_year: int | None) -> Until:
    """The last financial year in which the phase-in text applies."""
    text = text or ""
    years = {int(m.group(1)) - 1 for m in _PRIOR.finditer(text)}
    relative = [_WORDS[(m.group(1) or "").lower() or None] for m in _FIRST.finditer(text)]
    partial = ":" in text and not text.lower().startswith(("qualitative", "quantitative"))
    if relative and first_reporting_year is None:
        return Until(None, partial, True)
    years |= {first_reporting_year + n - 1 for n in relative}
    if len(years) != 1:
        return Until(None, partial, False)
    return Until(years.pop(), partial, False)


def period_year(period) -> int:
    """The financial year of a reporting period: the year in which it ends."""
    return period.end_date.year


def has_expired(text: str, first_reporting_year: int | None, period) -> bool:
    """True when the tool can tell that the phase-in no longer applies in this period."""
    found = until(text, first_reporting_year)
    return found.last_year is not None and period_year(period) > found.last_year
