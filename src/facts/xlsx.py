"""Excel export of the facts (SPEC 5.7, step 38). These kinds of sheets:

1. Facts: the same rows and columns as the CSV export (row 1 column names, row 2 what each column means).
2. One wide sheet per theme: a row per entity in the order of the consolidation tree, a column per datapoint with its
   dimensions and unit, and the amounts. Sub-consolidation and group rows add up only columns that can be added up
   (see SUMMABLE); other cells stay empty there, because a share or an average is not a sum.
3. Data quality (group export only): the counts of the data quality page.
4. GHG accounts (group export, step 46) and Accounts and dimensions (group export, step 49): per node of the entity
   tree the account tree of the page, with the consolidation columns Local, Translated (EUR), Share, Elimination and
   Consolidated (SPEC 5.1).

Amounts are exact decimals; sums are deterministic code. Nothing is rounded here."""

import re
from decimal import Decimal
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Font

from core.texts import t

from . import dimensions as dim
from .export import _cell, descriptions, header

# Rows whose amounts can be added up across entities: answers and spend lines (inputs), emissions, energy, energy mix,
# water consumption and key material weights. Other calculated rows are shares, rates or averages.
SUMMABLE_LINES = ("ANS-", "SPL-", "EMR-", "ENR-", "MIX-", "WAT-", "KMT-")
NOT_SUMMABLE_UNITS = {"percent", "ratio", "rate", "days", "kg_co2e_per_kwh", dim.NONE}
TOPIC = re.compile(r"^(E[1-5]|S[1-4]|G1)$")


def theme_of(datapoint):
    """ESRS26_E1-7_04 -> E1; datapoints of ESRS 2 (BP, GOV, SBM, IRO) -> ESRS2."""
    part = datapoint.split("_")[1] if "_" in datapoint else datapoint
    topic = part.split("-")[0]
    return topic if TOPIC.match(topic) else "ESRS2"


def summable(fact):
    return fact.line.startswith(SUMMABLE_LINES) and fact.unit not in NOT_SUMMABLE_UNITS


def _column(fact):
    dims = [fact.ud[k] for k in dim.USER_DEFINED if fact.ud.get(k, dim.NONE) != dim.NONE]
    return (fact.datapoint, tuple(dims), fact.unit)


def _bold(sheet, row=1):
    for cell in sheet[row]:
        cell.font = Font(bold=True)


def _facts_sheet(book, facts):
    sheet = book.create_sheet(t("xlsx.sheet.facts"))
    sheet.append(header())
    sheet.append(descriptions())
    _bold(sheet)
    for fact in facts:
        sheet.append([fact.amount if c == "amount" and fact.amount is not None else _cell(fact, c) for c in dim.COLUMNS])
    sheet.freeze_panes = "A3"


def _wide_sheet(book, theme, facts, rows):
    """rows: [(label, depth, entity names under it or None for an entity row, own name)] in tree order. The own name
    is the entity of the facts that sit on the row itself: the entity, the group for the group row (its own answers),
    or None for a sub-consolidation."""
    numeric = [f for f in facts if f.amount is not None]
    if not numeric:
        return
    columns = sorted({_column(f) for f in numeric})
    sheet = book.create_sheet(t(f"grid.topic.{theme}")[:31])
    sheet.append([t("xlsx.col.unit_or_entity")] + [c[0] for c in columns])
    sheet.append([t("xlsx.col.dimensions")] + [" · ".join(c[1]) for c in columns])
    sheet.append([t("xlsx.col.unit")] + [c[2] for c in columns])
    for r in (1, 2, 3):
        _bold(sheet, r)
    values = {}  # (entity, column) -> amount
    can_sum = {}
    for f in numeric:
        key = (f.entity, _column(f))
        values[key] = values.get(key, Decimal(0)) + f.amount
        can_sum[_column(f)] = can_sum.get(_column(f), True) and summable(f)
    for label, depth, members, own in rows:
        line = ["  " * depth + label]
        for c in columns:
            if members is None or (own, c) in values:  # an entity, or an answer of the group itself
                line.append(values.get((own, c)))
            elif can_sum[c]:
                found = [values[(m, c)] for m in members if (m, c) in values]
                line.append(sum(found, Decimal(0)) if found else None)
            else:
                line.append(None)
        sheet.append(line)
        if members is not None:
            sheet.cell(row=sheet.max_row, column=1).font = Font(bold=True)
    sheet.column_dimensions["A"].width = 36
    sheet.freeze_panes = "B4"


def _quality_sheet(book, quality_rows):
    from review.quality import LABELS

    sheet = book.create_sheet(t("quality.title"))
    sheet.append([t("home.col.entity"), t("entity.col.theme"), t("quality.col.answers")]
                 + [f"{t('answer.label.' + l)}" for l in LABELS] + [f"{t('answer.label.' + l)} %" for l in LABELS])
    _bold(sheet)
    for row in quality_rows:
        for theme, counts in [("", row["all"])] + row["themes"]:
            sheet.append([row["entity"].name, t(f"grid.topic.{theme}") if theme else t("quality.all_themes"), counts["total"]]
                         + [counts[l]["count"] for l in LABELS] + [counts[l]["share"] for l in LABELS])


def _accounts_sheet(book, run, emissions, columns):
    """GHG accounts (step 46): a row per account in tree order, a column per node of the entity tree. columns:
    [(label, entity ids)]. Every value comes from calculations.accounts, the same code as the screen."""
    from calculations import accounts

    sheet = book.create_sheet(t("accounts.sheet")[:31])
    sheet.append([t("accounts.sheet_note", run=run.id)])
    sheet.append([t("accounts.col.account")] + [label for label, _ in columns])
    _bold(sheet, 2)
    per_column = [accounts.values([r for r in emissions if r.entity_id in ids]) for _, ids in columns]
    for account in accounts.build(emissions):
        sheet.append(["  " * account.depth + account.label] + [v.get(account.key) for v in per_column])
        if account.is_parent or account.is_total:
            sheet.cell(row=sheet.max_row, column=1).font = Font(bold=True)
    sheet.column_dimensions["A"].width = 60
    sheet.freeze_panes = "B3"


def hierarchy_cells(row):
    """The consolidation columns of one row of the account tree as Excel values (step 49): the same rules as the page
    Accounts and dimensions (SPEC 5.1). Numbers stay numbers; an empty cell is no value, not 0."""
    if row.kind == "requirement":
        return [None] * 6
    v = row.value
    if v is None:
        return [None] * 6
    local_unit = v.local_unit if v.local is not None else None
    if not v.consolidates:
        return [v.local, local_unit, None, None, None, t("hierarchy.not_consolidated")]
    if v.ratio:
        return [v.local, local_unit, None, None, None, v.consolidated]
    translated = t("hierarchy.no_rate") if v.translated is None and v.local is not None else v.translated
    return [v.local, local_unit, translated, v.share, v.elimination, v.consolidated]


def _hierarchy_sheet(book, blocks):
    """Accounts and dimensions (step 49, SPEC 5.7): per node of the entity tree and per topic the account tree of the
    page, with the columns Local, Translated (EUR), Share, Elimination and Consolidated. blocks: [(node, depth,
    [(topic, rows)])], built with facts.hierarchy, the same code as the page."""
    sheet = book.create_sheet(t("hierarchy.title")[:31])
    sheet.append([t("hierarchy.sheet_note")])
    sheet.append([t("accounts.node"), t("hierarchy.topic"), t("accounts.col.account"), t("compare.col.unit"),
                  t("hierarchy.col.local"), t("hierarchy.col.local_unit"), t("hierarchy.col.translated"),
                  t("hierarchy.col.share"), t("hierarchy.col.elimination"), t("hierarchy.col.consolidated")])
    _bold(sheet, 2)
    for node, depth, topics in blocks:
        for topic, rows in topics:
            for row in rows:
                sheet.append(["  " * depth + node, t(f"grid.topic.{topic}"), "  " * row.depth + row.label, row.unit]
                             + hierarchy_cells(row))
                if row.has_children or row.kind == "requirement":
                    sheet.cell(row=sheet.max_row, column=3).font = Font(bold=True)
    sheet.column_dimensions["A"].width = 30
    sheet.column_dimensions["C"].width = 70
    sheet.freeze_panes = "D3"
    sheet.auto_filter.ref = f"A2:J{sheet.max_row}"


def build(facts, rows, theme=None, quality_rows=None, accounts=None, hierarchy=None) -> bytes:
    """facts: the facts the user may see; rows: the tree rows for the wide sheets; theme: only this theme."""
    if theme:
        facts = [f for f in facts if theme_of(f.datapoint) == theme]
    book = Workbook()
    book.remove(book.active)
    _facts_sheet(book, facts)
    from datarequests.grid import topic_order

    themes = sorted({theme_of(f.datapoint) for f in facts}, key=topic_order)
    for th in themes:
        _wide_sheet(book, th, [f for f in facts if theme_of(f.datapoint) == th], rows)
    if accounts is not None:
        _accounts_sheet(book, *accounts)
    if hierarchy:
        _hierarchy_sheet(book, hierarchy)
    if quality_rows is not None:
        _quality_sheet(book, quality_rows)
    out = BytesIO()
    book.save(out)
    return out.getvalue()


def tree_rows(group, entities, with_group_row=True):
    """Rows for the wide sheets: the group (all entities), then each sub-consolidation (the entities under it) and its
    entities, in the order of the consolidation tree. Group-level answers have the group name as entity: they sit on
    the group row."""
    from tenancy.structure import descendant_unit_ids, tree

    names = [e.name for e in entities]
    rows = [(group.cons_name, 0, names, group.name)] if with_group_row else []
    ids = {e.id for e in entities}
    for row in tree(group, [e for e in entities]):
        if "unit" in row:
            under = set(group.entities.filter(unit_id__in=descendant_unit_ids(row["unit"]), id__in=ids).values_list("name", flat=True))
            if under:
                rows.append((row["unit"].cons_name, row["depth"] + 1, sorted(under), None))
        else:
            rows.append((row["entity"].name, row["depth"] + 1, None, row["entity"].name))
    return rows
