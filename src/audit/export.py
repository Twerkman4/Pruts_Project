"""CSV export of the audit log (SPEC 5.7). Same file rules as the fact export: byte order mark, column names,
delimiter in the notation of the user."""

import csv
import io
import json

from core import numbers
from core.texts import t

COLUMNS = ["when", "who", "action", "object", "old", "new", "reason"]


def _json(value):
    return "" if value is None else json.dumps(value, ensure_ascii=False, sort_keys=True)


def to_csv(entries) -> str:
    out = io.StringIO()
    writer = csv.writer(out, delimiter=numbers.CSV_DELIMITER[numbers.current()], lineterminator="\r\n")
    writer.writerow([t(f"audit.col.{c}") for c in COLUMNS])
    for e in entries:
        writer.writerow(
            [
                e.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                e.actor_label,
                t(f"audit_action.{e.action}"),
                e.object_label,
                _json(e.old_value),
                _json(e.new_value),
                e.reason,
            ]
        )
    return "﻿" + out.getvalue()
