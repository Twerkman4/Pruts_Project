"""Own workforce metrics of ESRS S1-8, S1-9 and S1-11 to S1-16 (step 27b). Deterministic code, exact decimals, nothing
stored.

Each entity gives counts, hours and amounts, never data of a person (SPEC 8):
- S1_8 employees paid below the adequate wage benchmark (only when the group says not all are paid one, AR 18);
- S1_9 employees with disabilities, S1_10 employees with a performance and career development review, S1_19 employees
  entitled to family-related leave;
- S1_11 training hours of employees;
- S1_12 people covered by the health and safety management system, S1_13 fatalities from work-related accidents,
  S1_14 fatalities from work-related ill health, S1_15 recordable work-related accidents, S1_16 hours worked,
  S1_17 cases of recordable work-related ill health, S1_18 days lost;
- S1_20 gross pay and paid hours per gender, in the entity's local currency;
- S1_21 incidents of discrimination, S1_22 human rights incidents, S1_23 fines, penalties and compensation in local
  currency.
The kind 'non_employee' only counts when the group switched non-employees on (S1 AR 12, datarequests.conditions).

The tool adds first and divides last, so a figure of a sub-consolidation or the group is weighted (plan "Plan S1 tot en
met S4"). The employees (headcount at the end of the period) come from S1_1 (calculations.workforce):
- share of employees (S1-9_03, S1-11_01, S1-12_01, S1-14_01) = count / employees x 100 (AR 22);
- training hours per employee (S1-12_02) = training hours / employees (AR 23);
- health and safety coverage (S1-13_01) = covered / (employees + non-employees) x 100, on headcount (AR 24);
- rate of recordable work-related accidents (S1-13_05) = accidents / hours worked x 1,000,000 (AR 25);
- gender pay gap (S1-15_01) = (average hourly pay of men - average hourly pay of women) / average hourly pay of men x 100,
  average hourly pay = gross pay in EUR / paid hours (AR 31; owner decision 6, 10 December 2026);
- annual total remuneration ratio (S1-15_02) = highest total remuneration / median total remuneration (AR 35), from the
  two amounts of the group;
- top management per gender (S1-8_02) = headcount of the gender / all top management x 100, from the group's counts.
Local currency becomes EUR with the exchange rates of the Cornerstone library, as for scope 3 (SPEC 6.3): amount / units
per USD of the currency x units per USD of EUR. A currency without a rate gives no EUR value; the entity is listed.

A figure only uses entities that gave every input it needs; the others are listed as incomplete. A count above its whole
is an error in the input: no figure from that entity, and the entity is listed. Percentages, rates, the hours per
employee and the ratio are rounded half up to one decimal; amounts in EUR to cents. Empty is not delivered (SPEC 5.3).
Subsidiaries count for 100%."""

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from datarequests.kinds import SEP

from .waste import percentage
from .workforce import GENDERS, _sum

ONE_DECIMAL, CENT = Decimal("0.1"), Decimal("0.01")
MILLION = Decimal("1000000")

BELOW_WAGE, DISABILITY, REVIEWS, TRAINING = "S1_8", "S1_9", "S1_10", "S1_11"
HS_COVERED, FATAL_ACCIDENTS, FATAL_ILL_HEALTH, ACCIDENTS, HOURS = "S1_12", "S1_13", "S1_14", "S1_15", "S1_16"
ILL_HEALTH, DAYS_LOST, FAMILY_LEAVE, PAY = "S1_17", "S1_18", "S1_19", "S1_20"
DISCRIMINATION, HUMAN_RIGHTS, FINES = "S1_21", "S1_22", "S1_23"
KEYS = [BELOW_WAGE, DISABILITY, REVIEWS, TRAINING, HS_COVERED, FATAL_ACCIDENTS, FATAL_ILL_HEALTH, ACCIDENTS, HOURS,
        ILL_HEALTH, DAYS_LOST, FAMILY_LEAVE, PAY, DISCRIMINATION, HUMAN_RIGHTS, FINES]
SINGLE = {BELOW_WAGE: "below_wage", DISABILITY: "disability", REVIEWS: "reviews", TRAINING: "training_hours",
          FATAL_ILL_HEALTH: "fatal_ill_health", ILL_HEALTH: "ill_health", DAYS_LOST: "days_lost",
          FAMILY_LEAVE: "family_leave", DISCRIMINATION: "discrimination", HUMAN_RIGHTS: "human_rights", FINES: "fines"}
BY_WORKER = {HS_COVERED: "covered", FATAL_ACCIDENTS: "fatal_accidents", ACCIDENTS: "accidents", HOURS: "hours"}
EMPLOYEE, NON_EMPLOYEE, OTHER_WORKER = "employee", "non_employee", "other_worker"
PAY_GENDERS = ["male", "female"]
GROSS_PAY, PAID_HOURS = "gross_pay", "paid_hours"
EUR = "EUR"

# The ESRS datapoints the tool calculates here, from the official catalogue (test).
DATAPOINTS = {
    "top_management": "ESRS26_S1-8_02",
    "below_wage": "ESRS26_S1-9_03",
    "disability": "ESRS26_S1-11_01",
    "reviews": "ESRS26_S1-12_01",
    "training": "ESRS26_S1-12_02",
    "hs_coverage": "ESRS26_S1-13_01",
    "fatal_accidents": "ESRS26_S1-13_02",
    "fatal_ill_health": "ESRS26_S1-13_03",
    "accidents": "ESRS26_S1-13_04",
    "accident_rate": "ESRS26_S1-13_05",
    "ill_health": "ESRS26_S1-13_06",
    "days_lost": "ESRS26_S1-13_07",
    "family_leave": "ESRS26_S1-14_01",
    "pay_gap": "ESRS26_S1-15_01",
    "remuneration_ratio": "ESRS26_S1-15_02",
    "discrimination": "ESRS26_S1-16_01",
    "human_rights": "ESRS26_S1-16_02",
    "fines": "ESRS26_S1-16_03",
}


def _round(value, step=ONE_DECIMAL):
    return None if value is None else value.quantize(step, rounding=ROUND_HALF_UP)


def to_eur(amount, currency, rates):
    """Local currency to EUR with the Cornerstone rates per USD (SPEC 6.3). None without a rate."""
    if amount is None:
        return None
    if currency == EUR:
        return amount
    if currency not in rates or EUR not in rates:
        return None
    return amount / rates[currency] * rates[EUR]


def rates_for(period):
    """Units per USD per currency, from the released Cornerstone library, for the year of the period end."""
    from factors.models import ExchangeRate
    from scope3 import services as scope3_services

    library = scope3_services.cornerstone()
    if library is None:
        return {}
    return {r.currency: r.units_per_usd
            for r in ExchangeRate.objects.filter(library_version=library, year=period.end_date.year)}


@dataclass
class EntityConditions:
    entity: object
    employees: Decimal | None = None  # from S1_1 (calculations.workforce)
    non_employees: Decimal | None = None  # from S1_5, only when switched on
    workers: tuple = (EMPLOYEE,)  # worker types asked: employee, and non_employee when switched on
    values: dict = field(default_factory=dict)  # name -> value (SINGLE)
    by_worker: dict = field(default_factory=dict)  # (name, worker type) -> value (BY_WORKER)
    pay: dict = field(default_factory=dict)  # (gender, gross_pay | paid_hours) -> value in local currency or hours
    rates: dict = field(default_factory=dict)

    @property
    def country(self):
        return self.entity.country

    @property
    def currency(self):
        return self.entity.local_currency

    def value(self, name):
        return self.values.get(name)

    def worker_values(self, name, workers=None):
        """The values of the given worker types; None when one is not delivered."""
        values = [self.by_worker.get((name, w)) for w in (workers or self.workers)]
        return None if None in values else sum(values, Decimal("0"))

    @property
    def headcount_all(self):
        """Employees plus non-employees (when asked): the denominator of S1-13_01 (AR 24)."""
        if self.employees is None:
            return None
        if NON_EMPLOYEE not in self.workers:
            return self.employees
        return None if self.non_employees is None else self.employees + self.non_employees

    @property
    def missing_rate(self):
        return self.currency != EUR and (self.currency not in self.rates or EUR not in self.rates)

    def pay_eur(self, gender):
        return to_eur(self.pay.get((gender, GROSS_PAY)), self.currency, self.rates)

    def fines_eur(self):
        return to_eur(self.value("fines"), self.currency, self.rates)

    def errors(self):
        """Inputs that cannot be right: a part above its whole, or an amount without an exchange rate. Language keys."""
        out = []
        for name in ("below_wage", "disability", "reviews", "family_leave"):
            part = self.value(name)
            if part is not None and self.employees is not None and part > self.employees:
                out.append(f"conditions.error.{name}")
        covered = self.by_worker.get(("covered", EMPLOYEE))
        if covered is not None and self.employees is not None and covered > self.employees:
            out.append("conditions.error.covered")
        covered = self.by_worker.get(("covered", NON_EMPLOYEE))
        if NON_EMPLOYEE in self.workers and covered is not None and self.non_employees is not None and covered > self.non_employees:
            out.append("conditions.error.covered_non_employees")
        if self.missing_rate and (self.pay or self.value("fines") is not None):
            out.append("conditions.error.rate_missing")
        return out


def entities(request, entity_list, workforce_rows, period) -> list[EntityConditions]:
    """The answers per entity in a data request, with the employees from S1_1. Not applicable gives no value."""
    from datarequests.conditions import NON_EMPLOYEES, NOT_ALL_ADEQUATE, _holds
    from datarequests.models import Answer, AnswerLabel

    non_employees_on = _holds(NON_EMPLOYEES, request)
    keys = KEYS if _holds(NOT_ALL_ADEQUATE, request) else [k for k in KEYS if k != BELOW_WAGE]
    workers = (EMPLOYEE, NON_EMPLOYEE) if non_employees_on else (EMPLOYEE,)
    rates = rates_for(period)
    headcount = {r.entity.id: r for r in workforce_rows}
    rows = {}
    answers = (Answer.objects.filter(requested_question__request=request, entity__in=entity_list,
                                     requested_question__question__key__in=keys)
               .exclude(label=AnswerLabel.NOT_APPLICABLE).exclude(value__isnull=True)
               .select_related("entity", "requested_question__question").order_by("entity__name", "id"))

    def row_of(entity):
        if entity.id not in rows:
            wf = headcount.get(entity.id)
            rows[entity.id] = EntityConditions(
                entity=entity, employees=wf.employees if wf else None,
                non_employees=wf.non_employees if (wf and non_employees_on) else None, workers=workers, rates=rates)
        return rows[entity.id]

    for a in answers:
        row = row_of(a.entity)
        key = a.requested_question.question.key
        if key in SINGLE:
            row.values[SINGLE[key]] = a.value
        elif key in BY_WORKER:
            if a.kind == NON_EMPLOYEE and not non_employees_on:
                continue  # switched off by the group
            row.by_worker[(BY_WORKER[key], a.kind)] = a.value
        elif key == PAY:
            gender, part = a.kind.split(SEP)
            row.pay[(gender, part)] = a.value
    return list(rows.values())


def _share(rows, name, denominator=lambda r: r.employees):
    """Sum of counts / sum of denominators x 100, over entities that gave both and whose count is possible."""
    pairs = [(r.value(name), denominator(r)) for r in rows]
    pairs = [(n, d) for n, d in pairs if n is not None and d is not None and n <= d]
    if not pairs:
        return None
    return percentage(sum((n for n, _ in pairs), Decimal("0")), sum((d for _, d in pairs), Decimal("0")))


@dataclass
class ConditionsTotals:
    rows: list

    @property
    def workers(self):
        return self.rows[0].workers if self.rows else (EMPLOYEE,)

    def total(self, name):
        return _sum(r.value(name) for r in self.rows)

    def below_wage(self):
        return _share(self.rows, "below_wage")

    def disability(self):
        return _share(self.rows, "disability")

    def reviews(self):
        return _share(self.rows, "reviews")

    def family_leave(self):
        return _share(self.rows, "family_leave")

    def training(self):
        """S1 AR 23: training hours / employees, over the entities that gave both."""
        pairs = [(r.value("training_hours"), r.employees) for r in self.rows]
        pairs = [(n, d) for n, d in pairs if n is not None and d]
        if not pairs:
            return None
        return _round(sum((n for n, _ in pairs), Decimal("0")) / sum((d for _, d in pairs), Decimal("0")))

    def hs_coverage(self):
        """S1 AR 24: covered employees and non-employees / employees and non-employees x 100."""
        pairs = []
        for r in self.rows:
            covered, whole = r.worker_values("covered"), r.headcount_all
            if covered is None or whole is None or "conditions.error.covered" in r.errors() \
                    or "conditions.error.covered_non_employees" in r.errors():
                continue
            pairs.append((covered, whole))
        if not pairs:
            return None
        return percentage(sum((n for n, _ in pairs), Decimal("0")), sum((d for _, d in pairs), Decimal("0")))

    def worker_total(self, name, worker):
        return _sum(r.by_worker.get((name, worker)) for r in self.rows)

    def fatal_accidents(self):
        """S1 paragraph 37 (b) (i): employees, non-employees (when asked) and other workers on the sites."""
        return _sum(r.worker_values("fatal_accidents", r.workers + (OTHER_WORKER,)) for r in self.rows)

    def accidents(self):
        return _sum(r.worker_values("accidents") for r in self.rows)

    def accident_rate(self, worker=None):
        """S1 AR 25: recordable accidents / hours worked x 1,000,000; per worker type or for all asked types."""
        pairs = []
        for r in self.rows:
            workers = (worker,) if worker else r.workers
            n, d = r.worker_values("accidents", workers), r.worker_values("hours", workers)
            if n is not None and d:
                pairs.append((n, d))
        if not pairs:
            return None
        return _round(sum((n for n, _ in pairs), Decimal("0")) / sum((d for _, d in pairs), Decimal("0")) * MILLION)

    def _pay_rows(self):
        return [r for r in self.rows if all(r.pay.get((g, p)) is not None for g in PAY_GENDERS for p in (GROSS_PAY, PAID_HOURS))
                and not r.missing_rate]

    def hourly_pay(self, gender):
        """Average gross hourly pay in EUR of a gender: gross pay in EUR / paid hours (AR 31)."""
        rows = self._pay_rows()
        hours = sum((r.pay[(gender, PAID_HOURS)] for r in rows), Decimal("0"))
        if not rows or not hours:
            return None
        return sum((r.pay_eur(gender) for r in rows), Decimal("0")) / hours

    def pay_gap(self):
        men, women = self.hourly_pay("male"), self.hourly_pay("female")
        if men is None or women is None or men == 0:
            return None
        return _round((men - women) / men * Decimal("100"))

    def fines(self):
        values = [r.fines_eur() for r in self.rows if r.value("fines") is not None and not r.missing_rate]
        return _round(sum(values, Decimal("0")), CENT) if values else None

    @property
    def incomplete(self):
        """Entities whose answers cannot be used yet: a share without the employees of S1_1, or a set of kinds that is
        only partly given (pay and hours per gender, a value per worker type). Questions that do not apply to an entity
        are not asked, so they do not make it incomplete; the data request shows what is still open."""
        out = []
        for r in self.rows:
            needs_employees = any(r.value(n) is not None for n in ("below_wage", "disability", "reviews", "family_leave",
                                                                    "training_hours"))
            pay = [r.pay.get((g, p)) is not None for g in PAY_GENDERS for p in (GROSS_PAY, PAID_HOURS)]
            partial = any(pay) and not all(pay)
            for name in BY_WORKER.values():
                workers = r.workers + ((OTHER_WORKER,) if name == "fatal_accidents" else ())
                given = [r.by_worker.get((name, w)) is not None for w in workers]
                partial = partial or (any(given) and not all(given))
            if (needs_employees and r.employees is None) or partial:
                out.append(r.entity)
        return out

    @property
    def errors(self):
        return [(r.entity, key) for r in self.rows for key in r.errors()]

    def countries(self):
        """Per country: the share of employees paid below the adequate wage benchmark (S1-9 paragraph 29)."""
        by_country = {}
        for r in self.rows:
            by_country.setdefault(r.country, []).append(r)
        return [{"country": c, "below_wage": ConditionsTotals(rows).below_wage()} for c, rows in sorted(by_country.items())]


def totals(rows) -> ConditionsTotals:
    """Totals of any selection of entities: one entity, a sub-consolidation or the group. The same code for each."""
    return ConditionsTotals(rows=list(rows))


def top_management(counts):
    """S1-8_02: per gender, headcount / all top management x 100. counts: gender -> headcount (None if not given)."""
    if any(counts.get(g) is None for g in GENDERS):
        return {g: None for g in GENDERS}
    whole = sum((counts[g] for g in GENDERS), Decimal("0"))
    return {g: percentage(counts[g], whole) for g in GENDERS}


def remuneration_ratio(highest, median):
    """S1-15_02 (AR 35): highest total remuneration / median total remuneration, half up to one decimal."""
    if highest is None or median is None or median == 0:
        return None
    return _round(highest / median)


def group_inputs(period):
    """The group's counts of top management (S1-8_01) and the two amounts of the ratio (S1-15_02), from its answers."""
    from disclosures.models import NarrativeAnswer

    answers = {(a.datapoint_id, a.part): a.amount for a in NarrativeAnswer.objects.filter(
        section__period=period, section__topic_code="S1", not_applicable=False,
        datapoint_id__in=["ESRS26_S1-8_01", "ESRS26_S1-15_02"])}
    counts = {g: answers.get(("ESRS26_S1-8_01", g)) for g in GENDERS}
    return counts, answers.get(("ESRS26_S1-15_02", "highest")), answers.get(("ESRS26_S1-15_02", "median"))
