"""Key-material metrics of ESRS E5-4 paragraph 13 (step 24b). Deterministic code, exact decimals, nothing stored.

The group admin lists the key materials (UD6). Per entity the entity gives, per key material, the total weight and the
secondary part in tonnes (question E5_3, kinds 'km<id>.total' and 'km<id>.secondary'). The tool calculates the total
weight of all key materials (13 b), the weight and share of each (13 c) and the secondary weight and share (13 d).
Shares are rounded half up to one decimal. Empty is not delivered (SPEC 5.3). Subsidiaries count for 100% (SPEC 5.1)."""

from dataclasses import dataclass
from decimal import Decimal

from datarequests.kinds import KEY_MATERIALS, SEP, material_id

from .waste import percentage

DATAPOINTS = {
    "description": "ESRS26_E5-4_01",
    "all_total": "ESRS26_E5-4_02",
    "total": "ESRS26_E5-4_03",
    "secondary": "ESRS26_E5-4_04",
}


def _sum(values):
    values = [v for v in values if v is not None]
    return sum(values, Decimal("0")) if values else None


@dataclass
class MaterialRow:
    material: object
    total: Decimal | None
    secondary: Decimal | None
    share: Decimal | None  # of the weight of all key materials
    secondary_share: Decimal | None  # secondary part of this material


@dataclass
class MaterialTotals:
    rows: list
    total: Decimal | None
    secondary: Decimal | None
    secondary_share: Decimal | None  # secondary weight of all key materials / their total weight


def values(request, entities) -> list:
    """(entity id, key material id, part, tonnes) for every delivered answer of E5_3."""
    from datarequests.models import Answer, AnswerLabel

    out = []
    for a in (Answer.objects.filter(requested_question__request=request, entity__in=entities,
                                    requested_question__question__key=KEY_MATERIALS)
              .exclude(label=AnswerLabel.NOT_APPLICABLE).exclude(value__isnull=True).order_by("id")):
        first, part = a.kind.split(SEP)
        out.append((a.entity_id, material_id(first), part, a.value))
    return out


def totals(materials, rows) -> MaterialTotals:
    """Totals of any selection of the answer rows (one entity, a sub-consolidation or the group)."""
    per = {m.id: {"total": _sum(v for _, mid, p, v in rows if mid == m.id and p == "total"),
                  "secondary": _sum(v for _, mid, p, v in rows if mid == m.id and p == "secondary")} for m in materials}
    total = _sum(x["total"] for x in per.values())
    secondary = _sum(x["secondary"] for x in per.values())
    out = [MaterialRow(m, per[m.id]["total"], per[m.id]["secondary"], percentage(per[m.id]["total"], total),
                       percentage(per[m.id]["secondary"], per[m.id]["total"])) for m in materials]
    return MaterialTotals(out, total, secondary, percentage(secondary, total))


def problems(rows) -> list:
    """(entity id, key material id) where the secondary part is above the total: the values do not fit."""
    by = {}
    for entity_id, mid, part, value in rows:
        by.setdefault((entity_id, mid), {})[part] = value
    return [k for k, v in by.items() if v.get("total") is not None and v.get("secondary") is not None and v["secondary"] > v["total"]]
