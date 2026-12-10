"""CSV export of facts (SPEC 5.7). Row 1: column names. Row 2: what each column means. Then one row per fact.
Numbers in the notation of the user; the delimiter follows that notation (semicolon for 1.234,56)."""

import csv
import io

from core import numbers
from core.texts import t

from . import dimensions as dim


def header():
    return [t(f"facts.col.{c}") for c in dim.COLUMNS]


def descriptions():
    return [t(f"facts.col.{c}.help") for c in dim.COLUMNS]


def _cell(fact, column):
    value = fact.value(column)
    if column == "amount":
        return numbers.format_number(value) if value is not None else ""
    if column == "entered_at":
        return value.strftime("%Y-%m-%d %H:%M") if value else ""
    if column == "origin":
        return t(f"facts.origin.{value}")
    return "" if value is None else str(value)


def to_csv(facts) -> str:
    out = io.StringIO()
    writer = csv.writer(out, delimiter=numbers.CSV_DELIMITER[numbers.current()], lineterminator="\r\n")
    writer.writerow(header())
    writer.writerow(descriptions())
    for fact in facts:
        writer.writerow([_cell(fact, c) for c in dim.COLUMNS])
    return "﻿" + out.getvalue()  # byte order mark, so Excel reads UTF-8
