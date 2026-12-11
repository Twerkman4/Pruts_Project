"""Water metrics of ESRS E3-4 (step 23). Deterministic code, exact decimals, nothing stored.

Per site the entity gives withdrawal (E3_1), discharge (E3_2), recycled and reused (E3_3) and stored (E3_4) in m³.
The tool calculates per site: consumption = withdrawal - discharge (E3 AR 4: C = W - D). Consumption in areas with
water stress is the consumption of the sites that the group admin marked (E3 paragraph 16(b)).

Empty is not delivered (SPEC 5.3): a site without withdrawal or discharge has no consumption, and a total without
delivered values is None (shown as a dash). Subsidiaries count for 100% (SPEC 5.1)."""

from dataclasses import dataclass, field
from decimal import Decimal

QUESTIONS = {"E3_1": "withdrawal", "E3_2": "discharge", "E3_3": "recycled", "E3_4": "stored"}
METRICS = ["consumption", "consumption_water_stress", "withdrawal", "discharge", "recycled", "stored"]
# The ESRS datapoint of each metric (E3 paragraph 16 (a) to (f)), from the official catalogue (test).
DATAPOINTS = {
    "consumption": "ESRS26_E3-4_01",
    "consumption_water_stress": "ESRS26_E3-4_02",
    "withdrawal": "ESRS26_E3-4_03",
    "discharge": "ESRS26_E3-4_04",
    "recycled": "ESRS26_E3-4_05",
    "stored": "ESRS26_E3-4_06",
}


@dataclass
class SiteWater:
    site: object
    entity_id: int
    values: dict = field(default_factory=dict)  # metric -> Decimal; a missing metric is not delivered
    water_stress: bool = False

    @property
    def consumption(self):
        w, d = self.values.get("withdrawal"), self.values.get("discharge")
        if w is None or d is None:
            return None
        return w - d

    @property
    def negative(self):
        """Discharge above withdrawal: the values do not fit; the site gets no consumption until it is corrected."""
        c = self.consumption
        return c is not None and c < 0


@dataclass
class WaterTotals:
    totals: dict  # metric -> Decimal or None (not delivered)
    open_sites: list  # sites without withdrawal or discharge
    negative_sites: list  # sites where discharge is above withdrawal


def sites(request, entities, water_stress_ids=frozenset()) -> list[SiteWater]:
    """The water values per site of the given entities in a data request. Not applicable gives no value."""
    from datarequests.models import Answer, AnswerLabel

    rows = {}
    answers = (Answer.objects.filter(requested_question__request=request, entity__in=entities,
                                     requested_question__question__key__in=QUESTIONS)
               .exclude(label=AnswerLabel.NOT_APPLICABLE).exclude(value__isnull=True)
               .select_related("site", "requested_question__question").order_by("site__name", "id"))
    for a in answers:
        row = rows.setdefault(a.site_id, SiteWater(site=a.site, entity_id=a.entity_id, water_stress=a.site_id in water_stress_ids))
        row.values[QUESTIONS[a.requested_question.question.key]] = a.value
    return list(rows.values())


def _sum(values):
    values = [v for v in values if v is not None]
    return sum(values, Decimal("0")) if values else None


def totals(site_rows) -> WaterTotals:
    """Totals of any selection of sites: one entity, a sub-consolidation or the group. The same code for each."""
    good = [s for s in site_rows if not s.negative]
    out = {m: _sum(s.values.get(m) for s in site_rows) for m in ("withdrawal", "discharge", "recycled", "stored")}
    out["consumption"] = _sum(s.consumption for s in good)
    out["consumption_water_stress"] = _sum(s.consumption for s in good if s.water_stress)
    if out["consumption"] is not None and out["consumption_water_stress"] is None:
        out["consumption_water_stress"] = Decimal("0")  # every delivered site is outside water stress: an explicit 0
    return WaterTotals(out, [s for s in site_rows if s.consumption is None], [s for s in site_rows if s.negative])


def per_structure(group, site_rows):
    """Rows in the order of the consolidation tree, as for emissions (SPEC 5.1): sub-consolidations, then entities."""
    from tenancy.structure import descendant_unit_ids, tree

    with_values = {s.entity_id for s in site_rows}
    rows = []
    for row in tree(group, group.entities.filter(id__in=with_values).order_by("name")):
        if "unit" in row:
            ids = set(group.entities.filter(unit_id__in=descendant_unit_ids(row["unit"]), id__in=with_values).values_list("id", flat=True))
            if ids:
                rows.append({"unit": row["unit"], "depth": row["depth"], "totals": totals([s for s in site_rows if s.entity_id in ids])})
        else:
            entity = row["entity"]
            rows.append({"entity": entity, "depth": row["depth"], "totals": totals([s for s in site_rows if s.entity_id == entity.id])})
    return rows
