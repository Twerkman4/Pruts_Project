"""Compare a period with the previous one (SPEC 5.11, step 41). A read model on the fact layer: it stores nothing.

Numeric facts of both periods are added up per datapoint, user-defined dimensions and unit (the columns of the Excel
export), for the group, a sub-consolidation or one entity. List members (key materials, pollutants, supplier
categories) are names on the facts, so they match by name. A column that cannot be added up (a share, a rate, an
average) is only shown where it has a single value per period.

Difference = current - previous. Change = (current - previous) / previous x 100, half up to 0.1. A missing side or a
previous 0 gives no difference or change (shown as a dash), never 0. All exact decimals."""

import csv
import io
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from access.policy import Action, require
from esrs import catalogue

from . import services
from .xlsx import _column, summable, theme_of

ONE_DECIMAL = Decimal("0.1")
HUNDRED = Decimal("100")


@dataclass
class Row:
    theme: str
    datapoint: str
    dimensions: tuple
    unit: str
    previous: Decimal | None = None
    current: Decimal | None = None

    @property
    def name(self):
        try:
            return catalogue.load().datapoint(self.datapoint)["name"]
        except KeyError:
            return self.datapoint

    @property
    def reference(self):
        try:
            return services.reference(self.datapoint)
        except (KeyError, ValueError):
            return ""

    @property
    def difference(self):
        if self.previous is None or self.current is None:
            return None
        return self.current - self.previous

    @property
    def change_percent(self):
        if self.difference is None or self.previous == 0:
            return None
        return (self.difference / self.previous * HUNDRED).quantize(ONE_DECIMAL, rounding=ROUND_HALF_UP)


@dataclass
class Comparison:
    period: object
    previous: object
    rows: list = field(default_factory=list)
    current_run_approved: bool | None = None  # None: no run in that period
    previous_run_approved: bool | None = None

    def themes(self):
        seen = []
        for r in self.rows:
            if r.theme not in seen:
                seen.append(r.theme)
        return seen


def _run_state(group, period):
    from review.services import approved_run_id

    if services._run(group, period) is None:
        return None
    return approved_run_id(period) is not None


def _totals(facts):
    """(datapoint, dimensions, unit) -> amount; columns that cannot be added up keep only a single value."""
    sums, counts, can_sum = {}, {}, {}
    for f in facts:
        if f.amount is None:
            continue
        key = _column(f)
        sums[key] = sums.get(key, Decimal(0)) + f.amount
        counts[key] = counts.get(key, 0) + 1
        can_sum[key] = can_sum.get(key, True) and summable(f)
    return {k: v for k, v in sums.items() if can_sum[k] or counts[k] == 1}


def _in_scope(facts, group, entity_names):
    if entity_names is None:  # the whole group, including the group's own answers
        return facts
    return [f for f in facts if f.entity in entity_names and f.entity != group.name]


def compare(actor, group, period, entity_names=None) -> Comparison:
    """entity_names: None for the whole group, else the names of the entities to add up (a sub-consolidation or one
    entity). Group roles only: the group answers and other entities are in the result."""
    require(actor, Action.VIEW_GROUP, group)
    previous = period.previous()
    result = Comparison(period=period, previous=previous)
    current = _totals(_in_scope(services.facts(actor, group, period), group, entity_names))
    result.current_run_approved = _run_state(group, period)
    before = {}
    if previous is not None:
        before = _totals(_in_scope(services.facts(actor, group, previous), group, entity_names))
        result.previous_run_approved = _run_state(group, previous)
    for key in sorted(set(current) | set(before), key=lambda k: (theme_order(theme_of(k[0])), k)):
        datapoint, dims, unit = key
        result.rows.append(Row(theme=theme_of(datapoint), datapoint=datapoint, dimensions=dims, unit=unit,
                               previous=before.get(key), current=current.get(key)))
    return result


THEMES = ["ESRS2", "E1", "E2", "E3", "E4", "E5", "S1", "S2", "S3", "S4", "G1"]


def theme_order(theme):
    return THEMES.index(theme) if theme in THEMES else len(THEMES)


def to_csv(comparison, rows) -> str:
    from core.texts import t

    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow([t("compare.col.theme"), t("compare.col.datapoint"), t("compare.col.reference"), t("compare.col.name"),
                     t("compare.col.dimensions"), t("compare.col.unit"),
                     comparison.previous.name if comparison.previous else t("compare.col.previous"), comparison.period.name,
                     t("compare.col.difference"), t("compare.col.change")])
    for r in rows:
        writer.writerow([r.theme, r.datapoint, r.reference, r.name, " · ".join(r.dimensions), r.unit,
                         _plain(r.previous), _plain(r.current), _plain(r.difference), "" if r.change_percent is None else f"{r.change_percent:f}"])
    return out.getvalue()


def _plain(value):
    """Exact value in the CSV, without trailing zeros; empty for a missing value."""
    if value is None:
        return ""
    return f"{value.normalize():f}" if value != 0 else "0"

