"""Own workforce metrics of ESRS S1-5 to S1-7 (step 27). Deterministic code, exact decimals, nothing stored.

Each entity gives counts of people (headcount), never data of a person (SPEC 8):
- S1_1 employees at the end of the period, per gender x contract (permanent, temporary);
- S1_2 non-guaranteed hours employees (already counted in S1_1);
- S1_3 permanent employees at the start of the period and S1_4 permanent employees who left;
- S1_5 non-employees (only when the group switched it on, S1 AR 12);
- S1_6 employees covered by a collective bargaining agreement, S1_7 employees at sites with workers' representatives.

The tool adds counts first and divides last, so a percentage of a sub-consolidation or the group is weighted by
headcount (plan "Plan S1 tot en met S4"):
- rate of turnover = left / average permanent headcount x 100, average = (start + end) / 2 (S1 AR 11; owner decision
  4, 10 December 2026);
- collective bargaining coverage = covered / employees x 100 (S1 AR 14);
- coverage by workers' representatives = employees at sites with representatives / employees x 100 (S1 AR 16).
A ratio only uses entities that gave both its numerator and its denominator; the others are listed as incomplete.
A numerator above its denominator is an error in the input: no percentage, and the entity is listed.

Each entity is one country, from the entity details (owner decision, 10 December 2026). S1-5 paragraph 20 (b) lists the
countries with 50 or more employees, at most the ten largest. S1-7 splits by the EEA list of the owner (calculations.eea,
step 27f): paragraph 24 (b) whether there is a collective bargaining agreement in the EEA and the coverage per EEA
country with significant employment (the EEA countries of paragraph 20 (b)); paragraph 24 (c) the coverage outside the
EEA per region that the group admin gives each country (owner decision, 11 December 2026); paragraph 25 (a) the coverage by workers' representatives per such EEA country.

Percentages are rounded half up to one decimal. Empty is not delivered (SPEC 5.3). Subsidiaries count for 100%."""

from dataclasses import dataclass, field
from decimal import Decimal

from datarequests.kinds import SEP

from . import eea
from .waste import percentage

HEADCOUNT, NON_GUARANTEED, START, LEFT, NON_EMPLOYEES, BARGAINING, REPRESENTATIVES = (
    "S1_1", "S1_2", "S1_3", "S1_4", "S1_5", "S1_6", "S1_7")
KEYS = [HEADCOUNT, NON_GUARANTEED, START, LEFT, NON_EMPLOYEES, BARGAINING, REPRESENTATIVES]
SINGLE = {NON_GUARANTEED: "non_guaranteed", START: "start", LEFT: "left", NON_EMPLOYEES: "non_employees",
          BARGAINING: "bargaining", REPRESENTATIVES: "representatives"}
GENDERS = ["male", "female", "other", "not_reported"]
CONTRACTS = ["permanent", "temporary"]
CELLS = [(g, c) for g in GENDERS for c in CONTRACTS]

SIGNIFICANT = 50  # S1-5 paragraph 20 (b): countries with 50 or more employees
LARGEST = 10  # ... that are the ten largest countries

# The ESRS datapoints the tool calculates here, from the official catalogue (test).
DATAPOINTS = {
    "employees": "ESRS26_S1-5_01",
    "countries": "ESRS26_S1-5_02",
    "permanent": "ESRS26_S1-5_03",
    "temporary": "ESRS26_S1-5_04",
    "non_guaranteed": "ESRS26_S1-5_05",
    "turnover": "ESRS26_S1-5_06",
    "non_employees": "ESRS26_S1-6_01",
    "bargaining": "ESRS26_S1-7_01",
    "representatives": "ESRS26_S1-7_05",
    "bargaining_eea_any": "ESRS26_S1-7_02",
    "bargaining_eea": "ESRS26_S1-7_03",
    "bargaining_outside_eea": "ESRS26_S1-7_04",
}
TWO = Decimal("2")


@dataclass
class EntityWorkforce:
    entity: object
    cells: dict = field(default_factory=dict)  # (gender, contract) -> headcount; a missing cell is not delivered
    non_guaranteed: Decimal | None = None
    start: Decimal | None = None
    left: Decimal | None = None
    non_employees: Decimal | None = None
    bargaining: Decimal | None = None
    representatives: Decimal | None = None

    @property
    def country(self):
        return self.entity.country

    @property
    def headcount_complete(self):
        return all(c in self.cells for c in CELLS)

    @property
    def employees(self):
        """All employees at the end of the period; only when every cell of S1_1 is delivered."""
        return sum((self.cells[c] for c in CELLS), Decimal("0")) if self.headcount_complete else None

    @property
    def permanent_end(self):
        return sum((self.cells[(g, "permanent")] for g in GENDERS), Decimal("0")) if self.headcount_complete else None

    def errors(self):
        """Counts that cannot be right: a part above its whole. Language keys."""
        out = []
        for key, part, whole in [("workforce.error.non_guaranteed", self.non_guaranteed, self.employees),
                                 ("workforce.error.bargaining", self.bargaining, self.employees),
                                 ("workforce.error.representatives", self.representatives, self.employees)]:
            if part is not None and whole is not None and part > whole:
                out.append(key)
        return out


def entities(request, entity_list) -> list[EntityWorkforce]:
    """The workforce answers per entity in a data request. Not applicable gives no value."""
    from datarequests.models import Answer, AnswerLabel

    rows = {}
    answers = (Answer.objects.filter(requested_question__request=request, entity__in=entity_list,
                                     requested_question__question__key__in=KEYS)
               .exclude(label=AnswerLabel.NOT_APPLICABLE).exclude(value__isnull=True)
               .select_related("entity", "requested_question__question").order_by("entity__name", "id"))
    for a in answers:
        row = rows.setdefault(a.entity_id, EntityWorkforce(entity=a.entity))
        key = a.requested_question.question.key
        if key == HEADCOUNT:
            gender, contract = a.kind.split(SEP)
            row.cells[(gender, contract)] = a.value
        else:
            setattr(row, SINGLE[key], a.value)
    return list(rows.values())


def _sum(values):
    values = [v for v in values if v is not None]
    return sum(values, Decimal("0")) if values else None


def _ratio(rows, numerator, denominator):
    """Sum of numerators / sum of denominators x 100, over the entities that gave both and whose counts are possible."""
    pairs = [(numerator(r), denominator(r)) for r in rows]
    pairs = [(n, d) for n, d in pairs if n is not None and d is not None and n <= d]
    if not pairs:
        return None
    return percentage(sum((n for n, _ in pairs), Decimal("0")), sum((d for _, d in pairs), Decimal("0")))


def _turnover_parts(r):
    if r.left is None or r.start is None or r.permanent_end is None:
        return None, None
    return r.left, (r.start + r.permanent_end) / TWO


@dataclass
class WorkforceTotals:
    rows: list

    @property
    def cells(self):
        return {c: _sum(r.cells.get(c) for r in self.rows) for c in CELLS}

    def headcount(self, gender=None, contract=None):
        genders = [gender] if gender else GENDERS
        contracts = [contract] if contract else CONTRACTS
        cells = self.cells
        return _sum(cells[(g, c)] for g in genders for c in contracts)

    @property
    def employees(self):
        return self.headcount()

    @property
    def non_guaranteed(self):
        return _sum(r.non_guaranteed for r in self.rows)

    @property
    def non_employees(self):
        return _sum(r.non_employees for r in self.rows)

    @property
    def turnover(self):
        """S1 AR 11: left / average permanent headcount x 100, over the entities that gave start, end and leavers."""
        parts = [_turnover_parts(r) for r in self.rows]
        parts = [(n, d) for n, d in parts if n is not None and d]
        if not parts:
            return None
        return percentage(sum((n for n, _ in parts), Decimal("0")), sum((d for _, d in parts), Decimal("0")))

    @property
    def bargaining(self):
        return _ratio(self.rows, lambda r: r.bargaining, lambda r: r.employees)

    @property
    def representatives(self):
        return _ratio(self.rows, lambda r: r.representatives, lambda r: r.employees)

    @property
    def incomplete(self):
        """Entities that gave some workforce answers but not all cells of S1_1 or not all counts of S1_2 to S1_4."""
        return [r.entity for r in self.rows
                if not r.headcount_complete or None in (r.non_guaranteed, r.start, r.left)]

    @property
    def errors(self):
        return [(r.entity, key) for r in self.rows for key in r.errors()]

    def countries(self):
        """Per country: employees, coverage by collective bargaining and by workers' representatives. Largest first."""
        by_country = {}
        for r in self.rows:
            by_country.setdefault(r.country, []).append(r)
        out = []
        for country, rows in by_country.items():
            t_ = WorkforceTotals(rows)
            out.append({"country": country, "eea": eea.is_eea(country), "employees": _sum(r.employees for r in rows),
                        "bargaining": t_.bargaining, "representatives": t_.representatives})
        out.sort(key=lambda c: (-(c["employees"] or 0), c["country"]))
        return out

    def significant_countries(self):
        """S1-5 paragraph 20 (b): countries with 50 or more employees, at most the ten largest."""
        return [c for c in self.countries() if c["employees"] is not None and c["employees"] >= SIGNIFICANT][:LARGEST]

    def significant_eea_countries(self):
        """S1-7 paragraphs 24 (b) and 25 (a): the EEA countries among the countries of paragraph 20 (b)."""
        return [c for c in self.significant_countries() if c["eea"]]

    @property
    def bargaining_in_eea(self):
        """S1-7 paragraph 24 (b): True when an entity in an EEA country has employees covered by a collective
        bargaining agreement; False when the EEA entities gave 0; None without EEA answers."""
        values = [r.bargaining for r in self.rows if eea.is_eea(r.country) and r.bargaining is not None]
        return None if not values else any(v > 0 for v in values)

    def regions(self, region_of):
        """S1-7 paragraph 24 (c): collective bargaining coverage per region outside the EEA. region_of: country ->
        region from the group admin; a country without one is listed under region None."""
        by_region = {}
        for r in self.rows:
            if not eea.is_eea(r.country):
                by_region.setdefault(region_of.get(r.country), []).append(r)
        out = [{"region": region, "countries": sorted({r.country for r in rows}), "bargaining": WorkforceTotals(rows).bargaining}
               for region, rows in by_region.items()]
        out.sort(key=lambda x: (x["region"] is None, x["region"] or ""))
        return out

    @property
    def outside_eea(self):
        """The totals of the entities outside the EEA (S1-7 paragraph 24 (c), one region for now); None without any."""
        rows = [r for r in self.rows if not eea.is_eea(r.country)]
        return WorkforceTotals(rows) if rows else None


def totals(rows) -> WorkforceTotals:
    """Totals of any selection of entities: one entity, a sub-consolidation or the group. The same code for each."""
    return WorkforceTotals(rows=list(rows))


def per_structure(group, rows):
    """Rows in the order of the consolidation tree (SPEC 5.1): sub-consolidations, then entities."""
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
