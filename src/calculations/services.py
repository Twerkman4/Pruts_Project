"""Start a calculation run: read answers and released factors, call the engine, store the results (SPEC 6)."""

from decimal import Decimal

from django.db import transaction

from access.policy import Action, current_period, require
from audit.models import AuditAction
from audit.services import lock_chain, record
from datarequests.models import Answer
from datarequests.services import request_for
from factors.models import EmissionFactor, ExchangeRate, LibraryStatus
from scope3 import services as scope3_services
from scope3.models import CategoryStatus, Scope3Submission, SpendLine
from submissions.models import EntitySubmission, SubmissionStatus

from . import engine
from .models import BiogenicResult, CalculationRun, EmissionResult, EnergyResult

LIBRARIES = [("CO2emissiefactoren.nl", "2026 (downloaded 2026-12-09)"), ("AIB European Residual Mixes", "2025 results, version 1.0 (2026-05-26)")]
SCOPE3_LIBRARIES = [scope3_services.WTT, scope3_services.CORNERSTONE]


class CalculationError(ValueError):
    """Raised with a language-file key."""


def _factors(libraries=None, codes=None, year=None):
    libraries = libraries or LIBRARIES
    rows = EmissionFactor.objects.filter(
        library_version__status=LibraryStatus.RELEASED,
        library_version__name__in=[n for n, _ in libraries],
        library_version__version__in=[v for _, v in libraries],
    ).select_related("library_version")
    if codes is not None:
        rows = rows.filter(code__in=codes)
    if year is not None:
        rows = rows.filter(year=year)
    rows = [r for r in rows if (r.library_version.name, r.library_version.version) in libraries]
    libraries = {r.library_version for r in rows}
    factors = [
        engine.FactorIn(
            id=r.id,
            code=r.code,
            location=r.location,
            value=r.value,
            unit=r.unit,
            source=f"{r.library_version.name} {r.library_version.version}",
            basis=r.basis,
            mj_per_unit=r.energy_mj_per_unit,
            biogenic=r.biogenic_per_unit,
        )
        for r in rows
    ]
    return factors, sorted(libraries, key=lambda lib: lib.id)


def _answers(data_request, entity=None):
    rows = Answer.objects.filter(requested_question__request=data_request, requested_question__is_required=True)
    if entity is not None:
        rows = rows.filter(entity=entity)
    rows = rows.select_related("requested_question__question", "site", "entity").order_by("id")
    answers, by_id = [], {}
    for a in rows:
        by_id[a.id] = a
        answers.append(
            engine.AnswerIn(
                id=a.id,
                entity_id=a.entity_id,
                site_id=a.site_id,
                country=a.site.country if a.site_id else a.entity.country,
                key=a.requested_question.question.key,
                kind=a.kind,
                value=a.value,
                unit=a.unit,
                label=a.label,
            )
        )
    return answers, by_id


def _spend(period):
    """Scope 3 amounts of the period, and the Cornerstone factors and exchange rates they need."""
    rows = list(SpendLine.objects.filter(period=period).select_related("spend_category", "entity").order_by("id"))
    spend = [
        engine.SpendIn(
            id=r.id,
            entity_id=r.entity_id,
            scope3_category=r.spend_category.scope3_number,
            sector_code=r.spend_category.sector_code,
            amount=r.amount,
            currency=r.currency,
            country=r.supplier_country,
        )
        for r in rows
    ]
    library = scope3_services.cornerstone()
    year = period.end_date.year
    rates = {
        r.currency: r.units_per_usd for r in ExchangeRate.objects.filter(library_version=library, year=year)
    } if library else {}
    codes = {f"eeio.{s.sector_code}" for s in spend}
    factors, libraries = _factors([scope3_services.CORNERSTONE], codes, year) if spend else ([], [])
    factors = [f for f in factors if (f.code, f.location) in {(f"eeio.{s.sector_code}", s.country) for s in spend}]
    return spend, {r.id: r for r in rows}, factors, rates, libraries


@transaction.atomic
def run_calculation(actor, group):
    require(actor, Action.RUN_CALCULATION, group)
    period = current_period(group)
    data_request = request_for(period)
    if data_request is None:
        raise CalculationError("calc.error.no_data_request")
    factors, libraries = _factors()
    if not libraries:
        raise CalculationError("calc.error.no_factors")
    # Before reading: no answer or amount can change or be deleted while the run reads and stores its results.
    # Without it, a deleted answer broke the run and a saved answer could deadlock with it (load test, SPEC 8).
    lock_chain()
    answers, by_id = _answers(data_request)
    result = engine.calculate(answers, factors)

    # Scope 3: category 3 from the energy answers, spend-based categories from the amounts.
    if scope3_services.status_of(period, 3) == CategoryStatus.RELEVANT:
        wtt, wtt_libraries = _factors([scope3_services.WTT])
        result.emissions += engine.calculate_category3(answers, wtt)
        libraries = sorted(set(libraries) | set(wtt_libraries), key=lambda lib: lib.id)
    spend, spend_by_id, spend_factors, rates, spend_libraries = _spend(period)
    result.emissions += engine.calculate_spend(spend, spend_factors, rates)
    libraries = sorted(set(libraries) | set(spend_libraries), key=lambda lib: lib.id)

    submitted = sorted(
        EntitySubmission.objects.filter(period=period, theme="E1", status=SubmissionStatus.SUBMITTED)  # E1 per theme (step 32)
        .values_list("entity_id", flat=True)
    )
    run = CalculationRun.objects.create(
        group=group,
        period=period,
        data_request=data_request,
        libraries=[{"name": lib.name, "version": lib.version, "file_sha256": lib.file_sha256} for lib in libraries],
        submitted_entities=submitted,
        scope3_submitted_entities=sorted(
            Scope3Submission.objects.filter(period=period, status="submitted").values_list("entity_id", flat=True)
        ),
        started_by=actor,
    )
    def origin(line):
        if line.spend_line_id is not None:
            s = spend_by_id[line.spend_line_id]
            return {"question_key": "", "kind": "", "entered_by_id": s.entered_by_id, "entered_at": s.entered_at}
        a = by_id[line.answer_id]
        return {"question_key": a.requested_question.question.key, "kind": a.kind, "entered_by_id": a.entered_by_id,
                "entered_at": a.entered_at}

    EmissionResult.objects.bulk_create(
        [
            EmissionResult(
                run=run,
                entity_id=line.entity_id,
                site_id=line.site_id,
                answer_id=line.answer_id,
                spend_line_id=line.spend_line_id,
                scope3_category=line.scope3_category,
                exchange_rate=line.exchange_rate,
                amount_usd=line.amount_usd,
                **origin(line),
                scope=line.scope,
                category=line.category,
                method=line.method,
                quantity=line.quantity,
                unit=line.unit,
                factor_id=line.factor_id,
                factor_value=line.factor_value,
                factor_unit=line.factor_unit,
                factor_source=line.factor_source,
                factor_basis=line.factor_basis,
                kg_co2e=line.kg_co2e,
                status=line.status,
                data_quality=line.data_quality,
            )
            for line in result.emissions
        ]
    )
    EnergyResult.objects.bulk_create(
        [
            EnergyResult(
                run=run,
                entity_id=line.entity_id,
                site_id=line.site_id,
                answer_id=line.answer_id,
                carrier=line.carrier,
                quantity=line.quantity,
                unit=line.unit,
                mwh=line.mwh,
                renewable_mwh=line.renewable_mwh,
                status=line.status,
            )
            for line in result.energy
        ]
    )
    BiogenicResult.objects.bulk_create(  # step 58: apart from the scopes (E1 par. 31)
        [
            BiogenicResult(
                run=run,
                entity_id=line.entity_id,
                site_id=line.site_id,
                answer_id=line.answer_id,
                fuel=line.fuel,
                quantity=line.quantity,
                unit=line.unit,
                factor_id=line.factor_id,
                factor_value=line.factor_value,
                factor_unit=line.factor_unit,
                factor_source=line.factor_source,
                kg_co2=line.kg_co2,
                status=line.status,
                data_quality=line.data_quality,
            )
            for line in result.biogenic
        ]
    )
    sums = engine.totals(result.emissions)
    record(
        AuditAction.CREATE,
        actor=actor,
        obj=run,
        new={
            "libraries": run.libraries,
            "lines": len(result.emissions),
            "missing": sum(1 for line in result.emissions if line.status != "ok"),
            "kg_co2e": {f"scope{s} {m}": str(v) for (s, m), v in sorted(sums.items())},
        },
    )
    return run


def preview_entity(actor, entity):
    """Calculate (SPEC 5.3, step 10): scope 1 and 2 of one entity from its current answers, with the same engine and
    the newest released factors as a run. Nothing is stored: this is a preview, not a calculation run."""
    require(actor, Action.VIEW_ENTITY_DATA, entity)
    data_request = request_for(current_period(entity.group))
    if data_request is None:
        raise CalculationError("calc.error.no_data_request")
    factors, libraries = _factors()
    if not libraries:
        raise CalculationError("calc.error.no_factors")
    answers, _ = _answers(data_request, entity)
    result = engine.calculate(answers, factors)
    lines = [line for line in result.emissions if line.entity_id == entity.id]
    energy = [line for line in result.energy if line.entity_id == entity.id]
    biogenic = [line for line in result.biogenic if line.entity_id == entity.id]
    return {"lines": lines, "energy": energy, "biogenic": biogenic, "biogenic_summary": biogenic_summary(biogenic),
            "summary": summary(lines),
            "libraries": [f"{lib.name} {lib.version}" for lib in libraries]}


def latest_run(group, period):
    return CalculationRun.objects.filter(group=group, period=period).first() if period else None


def biogenic_summary(rows):
    """Biogenic CO2 in tonnes from the lines with status ok, and the number of open lines (step 58). None when no line is
    ok: not delivered is not 0 (SPEC 5.3). Never part of a scope total."""
    ok = [r.kg_co2 for r in rows if r.status == "ok" and r.kg_co2 is not None]
    return {"tonnes": (sum(ok, Decimal("0")) / Decimal("1000")) if ok else None,
            "missing": sum(1 for r in rows if r.status != "ok")}


SUMMARY_KEYS = {
    (1, "direct"): "scope1",
    (2, "location_based"): "scope2_location",
    (2, "market_based"): "scope2_market",
    (3, "average_data"): "scope3",
    (3, "spend_based"): "scope3",
}


def summary(rows):
    """Totals in tonnes CO2e per scope and method, from stored result rows with status ok, the number of ok lines per
    total, and the count of open lines. A total without any ok line is not delivered: screens show it as empty, never
    as 0 (owner decision, 10 December 2026)."""
    kg = {key: Decimal("0") for key in SUMMARY_KEYS.values()}
    lines = {key: 0 for key in SUMMARY_KEYS.values()}
    missing = 0
    for row in rows:
        if row.status != "ok":
            missing += 1
            continue
        key = SUMMARY_KEYS[(row.scope, row.method)]
        kg[key] += row.kg_co2e
        lines[key] += 1
    return {"tonnes": {key: value / 1000 for key, value in kg.items()}, "lines": lines, "missing": missing}


def scope3_by_category(rows):
    """Tonnes CO2e per scope 3 category number, and open lines per category, from stored result rows."""
    out = {}
    for row in rows:
        if row.scope != 3:
            continue
        item = out.setdefault(row.scope3_category, {"tonnes": Decimal("0"), "missing": 0})
        if row.status == "ok":
            item["tonnes"] += row.kg_co2e / 1000
        else:
            item["missing"] += 1
    return out


def energy_summary(rows, supplier_site_ids=frozenset()):
    """MWh per carrier, the total and the renewable part, from stored energy rows with status ok. The total and the
    renewable part come from the E1-7 energy mix, so every screen and export shows the same numbers (one source)."""
    from .energy_mix import calculate, lines_of

    rows = list(rows)
    per_carrier, missing = {}, 0
    for row in rows:
        if row.status != "ok":
            missing += 1
            continue
        per_carrier[row.carrier] = per_carrier.get(row.carrier, Decimal("0")) + row.mwh
    totals = calculate(lines_of(rows, supplier_site_ids)).totals
    total, renewable = totals["total"], totals["renewable"]
    return {"total": total, "renewable": renewable, "per_carrier": sorted(per_carrier.items()), "missing": missing}
