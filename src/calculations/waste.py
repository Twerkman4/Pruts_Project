"""Waste metrics of ESRS E5-5 paragraphs 16 and 17 (step 24). Deterministic code, exact decimals, nothing stored.

Per entity the entity gives the waste of its own operations (E5_1) in tonnes, one cell per hazardousness x treatment
(2 x 7), and the radioactive waste (E5_2) in kg. The tool calculates (E5 paragraph 16):
- total waste generated = the sum of the cells;
- the proportion diverted from disposal (preparation for reuse, recycling, other recovery), directed to disposal
  (incineration, landfill, other disposal) and with an unknown final destination, as a percentage of the total, with
  the breakdowns between hazardous and non-hazardous waste and by treatment.

Percentages are rounded half up to one decimal, each on its own, so they may add up to 99.9 or 100.1. Empty is not
delivered (SPEC 5.3): a total without delivered cells is None (shown as a dash), and there is no percentage of a total
that is None or 0. Subsidiaries count for 100% (SPEC 5.1)."""

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from datarequests.kinds import SEP

WASTE = "E5_1"
RADIOACTIVE = "E5_2"
HAZARDS = ["hazardous", "non_hazardous"]
DIVERTED = ["preparation_for_reuse", "recycling", "other_recovery"]
DISPOSAL = ["incineration", "landfill", "other_disposal"]
UNKNOWN = ["unknown"]
TREATMENTS = DIVERTED + DISPOSAL + UNKNOWN
GROUPS = {"diverted": DIVERTED, "disposal": DISPOSAL, "unknown": UNKNOWN}
CELLS = [(h, t) for h in HAZARDS for t in TREATMENTS]

# The ESRS datapoints (E5 paragraphs 16 (b) to (e) and 17), from the official catalogue (test).
DATAPOINTS = {
    "total": "ESRS26_E5-5_06",
    "diverted": "ESRS26_E5-5_07",
    "disposal": "ESRS26_E5-5_08",
    "unknown": "ESRS26_E5-5_09",
    "radioactive": "ESRS26_E5-5_10",
}

HUNDRED = Decimal("100")
ONE_DECIMAL = Decimal("0.1")


def percentage(part, total):
    """part / total x 100, half up to 0.1. None when the total is not delivered or 0."""
    if part is None or total is None or total == 0:
        return None
    return (part / total * HUNDRED).quantize(ONE_DECIMAL, rounding=ROUND_HALF_UP)


@dataclass
class EntityWaste:
    entity: object
    cells: dict = field(default_factory=dict)  # (hazardousness, treatment) -> tonnes; a missing cell is not delivered
    radioactive: Decimal | None = None  # kg

    @property
    def complete(self):
        return all(c in self.cells for c in CELLS)


def entities(request, entity_list) -> list[EntityWaste]:
    """The waste answers per entity in a data request. Not applicable gives no value."""
    from datarequests.models import Answer, AnswerLabel

    rows = {}
    answers = (Answer.objects.filter(requested_question__request=request, entity__in=entity_list,
                                     requested_question__question__key__in=[WASTE, RADIOACTIVE])
               .exclude(label=AnswerLabel.NOT_APPLICABLE).exclude(value__isnull=True)
               .select_related("entity", "requested_question__question").order_by("entity__name", "id"))
    for a in answers:
        row = rows.setdefault(a.entity_id, EntityWaste(entity=a.entity))
        if a.requested_question.question.key == RADIOACTIVE:
            row.radioactive = a.value
        else:
            hazard, treatment = a.kind.split(SEP)
            row.cells[(hazard, treatment)] = a.value
    return list(rows.values())


def _sum(values):
    values = [v for v in values if v is not None]
    return sum(values, Decimal("0")) if values else None


@dataclass
class WasteTotals:
    cells: dict  # (hazardousness, treatment) -> tonnes or None
    total: Decimal | None  # tonnes
    radioactive: Decimal | None  # kg
    incomplete: list  # entities with some cells still empty

    def tonnes(self, hazard=None, treatments=TREATMENTS):
        hazards = [hazard] if hazard else HAZARDS
        return _sum(self.cells[(h, t)] for h in hazards for t in treatments)

    def share(self, group, hazard=None):
        """Diverted, disposal or unknown, as a percentage of the total; optionally only the hazardous part."""
        return percentage(self.tonnes(hazard, GROUPS[group]), self.total)

    def treatment_share(self, treatment):
        return percentage(self.tonnes(None, [treatment]), self.total)


def totals(rows) -> WasteTotals:
    """Totals of any selection of entities: one entity, a sub-consolidation or the group. The same code for each."""
    cells = {c: _sum(r.cells.get(c) for r in rows) for c in CELLS}
    return WasteTotals(cells=cells, total=_sum(cells.values()), radioactive=_sum(r.radioactive for r in rows),
                       incomplete=[r.entity for r in rows if r.cells and not r.complete])


def per_structure(group, rows):
    """Rows in the order of the consolidation tree, as for emissions (SPEC 5.1): sub-consolidations, then entities."""
    from tenancy.structure import descendant_unit_ids, tree

    by_entity = {r.entity.id: r for r in rows}
    out = []
    for row in tree(group, group.entities.filter(id__in=by_entity).order_by("name")):
        if "unit" in row:
            ids = set(group.entities.filter(unit_id__in=descendant_unit_ids(row["unit"]), id__in=by_entity).values_list("id", flat=True))
            if ids:
                out.append({"unit": row["unit"], "depth": row["depth"], "totals": totals([by_entity[i] for i in ids])})
        else:
            entity = row["entity"]
            out.append({"entity": entity, "depth": row["depth"], "totals": totals([by_entity[entity.id]])})
    return out
