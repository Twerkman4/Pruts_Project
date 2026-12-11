"""Business conduct metrics of ESRS G1-4, G1-5 and G1-6 (step 28b, SPEC 5.10). Deterministic code, exact decimals, nothing
stored.

Each entity gives counts and amounts:
- G1_1 convictions and sanctions for violation of anti-corruption and anti-bribery laws in the period (G1 AR 5);
- G1_2 the fines for these, in local currency, as in the financial statements of the period (G1 AR 6);
- G1_3 political contributions in local currency, financial and in-kind together, direct and indirect, per type of
  recipient: political party, elected representative or candidate (AR 7), intermediary organisation (AR 8);
- G1_4 supplier invoices paid in the period: all, and paid within the standard payment terms;
- G1_5 legal proceedings for late payment outstanding on the last day of the period.

The tool adds first and divides last, so a figure of a sub-consolidation or the group is weighted:
- G1-4_01 = sum of G1_1; G1-6_05 = sum of G1_5;
- G1-4_02 = sum of G1_2 in EUR; G1-5_01 = sum of G1_3 in EUR, in total, per country (the entity's country, SPEC 5.9)
  and per type of recipient;
- G1-6_04 = invoices paid within standard terms / all invoices paid x 100, on the number of invoices (owner decision,
  11 December 2026), only over entities that gave both counts and whose counts are possible.
Local currency becomes EUR with the exchange rates of the Cornerstone library, as in S1 (SPEC 5.9). A currency without a
rate gives no EUR value; the entity is listed. Amounts in EUR are rounded to cents, the percentage half up to one decimal.
Empty is not delivered (SPEC 5.3). Subsidiaries count for 100%."""

from dataclasses import dataclass, field
from decimal import Decimal

from .waste import percentage
from .working_conditions import CENT, EUR, _round, rates_for, to_eur
from .workforce import _sum, per_structure as _per_structure

CONVICTIONS, FINES, CONTRIBUTIONS, INVOICES, PROCEEDINGS = "G1_1", "G1_2", "G1_3", "G1_4", "G1_5"
KEYS = [CONVICTIONS, FINES, CONTRIBUTIONS, INVOICES, PROCEEDINGS]
SINGLE = {CONVICTIONS: "convictions", FINES: "fines", PROCEEDINGS: "proceedings"}
RECIPIENTS = ["political_party", "elected_representative", "intermediary"]
ALL_INVOICES, WITHIN_TERMS = "all_invoices", "within_terms"

# The ESRS datapoints the tool calculates here, from the official catalogue (test).
DATAPOINTS = {
    "convictions": "ESRS26_G1-4_01",
    "fines": "ESRS26_G1-4_02",
    "contributions": "ESRS26_G1-5_01",
    "within_terms": "ESRS26_G1-6_04",
    "proceedings": "ESRS26_G1-6_05",
}


@dataclass
class EntityConduct:
    entity: object
    values: dict = field(default_factory=dict)  # convictions, fines (local currency), proceedings
    contributions: dict = field(default_factory=dict)  # recipient type -> amount in local currency
    invoices: dict = field(default_factory=dict)  # all_invoices | within_terms -> count
    rates: dict = field(default_factory=dict)

    @property
    def country(self):
        return self.entity.country

    @property
    def currency(self):
        return self.entity.local_currency

    def value(self, name):
        return self.values.get(name)

    @property
    def missing_rate(self):
        return self.currency != EUR and (self.currency not in self.rates or EUR not in self.rates)

    def fines_eur(self):
        return None if self.missing_rate else to_eur(self.value("fines"), self.currency, self.rates)

    def contribution_eur(self, recipient):
        return None if self.missing_rate else to_eur(self.contributions.get(recipient), self.currency, self.rates)

    @property
    def invoices_possible(self):
        """Both counts given and no more invoices within terms than all invoices."""
        paid, within = self.invoices.get(ALL_INVOICES), self.invoices.get(WITHIN_TERMS)
        return paid is not None and within is not None and within <= paid

    def errors(self):
        """Inputs that cannot be right. Language keys."""
        out = []
        paid, within = self.invoices.get(ALL_INVOICES), self.invoices.get(WITHIN_TERMS)
        if paid is not None and within is not None and within > paid:
            out.append("conduct.error.within_terms_above_all")
        if self.missing_rate and (self.value("fines") is not None or self.contributions):
            out.append("conduct.error.rate_missing")
        return out


def entities(request, entity_list, period) -> list[EntityConduct]:
    """The answers per entity in a data request. Not applicable gives no value."""
    from datarequests.models import Answer, AnswerLabel

    rates = rates_for(period)
    rows = {}
    answers = (Answer.objects.filter(requested_question__request=request, entity__in=entity_list,
                                     requested_question__question__key__in=KEYS)
               .exclude(label=AnswerLabel.NOT_APPLICABLE).exclude(value__isnull=True)
               .select_related("entity", "requested_question__question").order_by("entity__name", "id"))
    for a in answers:
        row = rows.setdefault(a.entity_id, EntityConduct(entity=a.entity, rates=rates))
        key = a.requested_question.question.key
        if key in SINGLE:
            row.values[SINGLE[key]] = a.value
        elif key == CONTRIBUTIONS:
            row.contributions[a.kind] = a.value
        elif key == INVOICES:
            row.invoices[a.kind] = a.value
    return list(rows.values())


def _eur_total(values):
    values = [v for v in values if v is not None]
    return _round(sum(values, Decimal("0")), CENT) if values else None


@dataclass
class ConductTotals:
    rows: list

    def total(self, name):
        return _sum(r.value(name) for r in self.rows)

    def fines(self):
        """G1-4_02: fines in EUR."""
        return _eur_total(r.fines_eur() for r in self.rows)

    def contributions(self, recipient=None):
        """G1-5_01: political contributions in EUR, for one type of recipient or all."""
        recipients = [recipient] if recipient else RECIPIENTS
        return _eur_total(r.contribution_eur(x) for r in self.rows for x in recipients)

    def contributions_by_country(self):
        """G1-5_01 per country (each entity is one country): total and per type of recipient."""
        by_country = {}
        for r in self.rows:
            by_country.setdefault(r.country, []).append(r)
        out = []
        for country, rows in sorted(by_country.items()):
            t_ = ConductTotals(rows)
            out.append({"country": country, "total": t_.contributions(),
                        "recipients": {x: t_.contributions(x) for x in RECIPIENTS}})
        return out

    def invoices(self, kind):
        return _sum(r.invoices.get(kind) for r in self.rows if r.invoices_possible)

    def within_terms(self):
        """G1-6_04: invoices paid within standard terms / all invoices paid x 100."""
        within, paid = self.invoices(WITHIN_TERMS), self.invoices(ALL_INVOICES)
        if within is None or not paid:
            return None
        return percentage(within, paid)

    @property
    def incomplete(self):
        """Entities that gave only one of the two invoice counts: their counts are not in the percentage yet. An entity
        with both counts 0 is listed as well, because it gives no percentage."""
        out = []
        for r in self.rows:
            given = [r.invoices.get(k) is not None for k in (ALL_INVOICES, WITHIN_TERMS)]
            if (any(given) and not all(given)) or (all(given) and r.invoices[ALL_INVOICES] == 0):
                out.append(r.entity)
        return out

    @property
    def errors(self):
        return [(r.entity, key) for r in self.rows for key in r.errors()]


def totals(rows) -> ConductTotals:
    """Totals of any selection of entities: one entity, a sub-consolidation or the group. The same code for each."""
    return ConductTotals(rows=list(rows))


def per_structure(group, rows):
    """Rows in the order of the consolidation tree (SPEC 5.1): sub-consolidations, then entities."""
    return [{**r, "totals": totals(r["totals"].rows)} for r in _per_structure(group, rows)]
