"""Scope 3 amounts in one grid (SPEC 6.3, step 34). The spend categories of the group are fixed rows; each has its
lines and one empty line. The grid reads and writes only through save_line and delete_line, so checks, rights, lock
and audit trail are the same as for one line. Saving is all or nothing."""

from dataclasses import dataclass, field

from django.db import transaction

from access.policy import Action, require
from core import numbers

from . import services
from .models import LineLabel

COLUMNS = ("a", "c", "k", "d", "l", "r")  # amount, currency, supplier country, description, label, reason


@dataclass
class Row:
    key: str  # "l<line id>" for a stored line, "n<spend category id>" for the empty line
    spend_category: object
    line: object = None
    amount: str = ""
    currency: str = ""
    country: str = ""
    description: str = ""
    label: str = LineLabel.MEASURED
    reason: str = ""
    error: str = ""  # language-file key
    open_comments: int = 0

    @property
    def is_new(self):
        return self.line is None


@dataclass
class Group:
    spend_category: object
    rows: list = field(default_factory=list)
    previous: list = field(default_factory=list)  # amounts of the previous period per currency (SPEC 5.11, step 41)


def add_previous(actor, entity, period, groups):
    """Put the amounts of the previous period, per spend category and currency, on each group. Read only: nothing is
    copied to this period. Returns the previous period, or None when there is none or the user may not see it."""
    from access.policy import decide

    from .models import SpendLine

    previous = period.previous()
    if previous is None or not decide(actor, Action.VIEW_ENTITY_DATA, entity, previous):
        return None
    sums = {}
    for ln in SpendLine.objects.filter(entity=entity, period=previous):
        key = (ln.spend_category_id, ln.currency)
        sums[key] = sums.get(key, 0) + ln.amount
    for g in groups:
        g.previous = [(currency, numbers.format_number(amount, 2)) for (sc, currency), amount in sorted(sums.items())
                      if sc == g.spend_category.id]
    return previous


def build(entity, period) -> list[Group]:
    """One group per spend category: the active ones in the order of the list, then inactive ones that still have
    lines. Empty lines get the currency and country of the entity."""
    lines = list(services.lines(entity, period))
    currency, country = entity.local_currency, services.default_country(entity)
    groups = []
    for sc in entity.group.spend_categories.all():
        mine = [ln for ln in lines if ln.spend_category_id == sc.id]
        if not sc.is_active and not mine:
            continue
        g = Group(sc)
        for ln in mine:
            g.rows.append(Row(
                key=f"l{ln.id}", spend_category=sc, line=ln, amount=numbers.format_number(ln.amount, 2),
                currency=ln.currency, country=ln.supplier_country, description=ln.description, label=ln.label,
                reason=ln.reason,
            ))
        if sc.is_active:
            g.rows.append(Row(key=f"n{sc.id}", spend_category=sc, currency=currency, country=country))
        groups.append(g)
    return groups


def _read(row, data):
    row.amount = data.get(f"a-{row.key}", row.amount)
    row.currency = data.get(f"c-{row.key}", row.currency)
    row.country = data.get(f"k-{row.key}", row.country)
    row.description = data.get(f"d-{row.key}", row.description)
    row.label = data.get(f"l-{row.key}", row.label)
    row.reason = data.get(f"r-{row.key}", row.reason)


def _changed(row):
    ln = row.line
    try:
        amount = services.parse_amount(row.amount)
    except services.Scope3Error:
        return True
    return (amount != ln.amount or row.currency.strip().upper() != ln.currency
            or row.country.strip().upper() != ln.supplier_country or row.description.strip() != ln.description
            or row.label != ln.label or row.reason.strip() != ln.reason)


class GridError(Exception):
    pass


def save(actor, entity, period, groups, data) -> int:
    """Store the changed rows. Returns the number of changed lines. Raises GridError when any row is wrong; the rows
    then carry their error and nothing is stored."""
    require(actor, Action.EDIT_SCOPE3, entity, period)
    rows = [r for g in groups for r in g.rows]
    for row in rows:
        _read(row, data)
    changed = 0
    with transaction.atomic():
        for row in rows:
            cleared = not row.amount.strip()
            try:
                if row.is_new:
                    if cleared:
                        continue  # an empty line stays empty
                elif cleared:
                    services.delete_line(actor, row.line)
                    changed += 1
                    continue
                elif not _changed(row):
                    continue
                services.save_line(
                    actor, entity, spend_category=row.spend_category, amount=row.amount, currency=row.currency,
                    supplier_country=row.country, description=row.description, label=row.label, reason=row.reason,
                    line=row.line, period=period,
                )
                changed += 1
            except services.Scope3Error as exc:
                row.error = str(exc)
        if any(r.error for r in rows):
            raise GridError
    return changed
