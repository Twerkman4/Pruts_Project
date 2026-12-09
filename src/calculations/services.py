"""Start a calculation run: read answers and released factors, call the engine, store the results (SPEC 6)."""

from decimal import Decimal

from django.db import transaction

from access.policy import Action, current_period, require
from audit.models import AuditAction
from audit.services import record
from datarequests.models import Answer
from datarequests.services import request_for
from factors.models import EmissionFactor, LibraryStatus
from submissions.models import EntitySubmission, SubmissionStatus

from . import engine
from .models import CalculationRun, EmissionResult, EnergyResult

LIBRARIES = [("CO2emissiefactoren.nl", "2026 (downloaded 2026-12-09)"), ("AIB European Residual Mixes", "2025 results, version 1.0 (2026-05-26)")]


class CalculationError(ValueError):
    """Raised with a language-file key."""


def _factors():
    rows = EmissionFactor.objects.filter(
        library_version__status=LibraryStatus.RELEASED,
        library_version__name__in=[n for n, _ in LIBRARIES],
        library_version__version__in=[v for _, v in LIBRARIES],
    ).select_related("library_version")
    rows = [r for r in rows if (r.library_version.name, r.library_version.version) in LIBRARIES]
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
        )
        for r in rows
    ]
    return factors, sorted(libraries, key=lambda lib: lib.id)


def _answers(data_request):
    rows = (
        Answer.objects.filter(requested_question__request=data_request, requested_question__is_required=True)
        .select_related("requested_question__question", "site", "entity")
        .order_by("id")
    )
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
    answers, by_id = _answers(data_request)
    result = engine.calculate(answers, factors)
    submitted = sorted(
        EntitySubmission.objects.filter(period=period, status=SubmissionStatus.SUBMITTED).values_list("entity_id", flat=True)
    )
    run = CalculationRun.objects.create(
        group=group,
        period=period,
        data_request=data_request,
        libraries=[{"name": lib.name, "version": lib.version, "file_sha256": lib.file_sha256} for lib in libraries],
        submitted_entities=submitted,
        started_by=actor,
    )
    EmissionResult.objects.bulk_create(
        [
            EmissionResult(
                run=run,
                entity_id=line.entity_id,
                site_id=line.site_id,
                answer_id=line.answer_id,
                question_key=by_id[line.answer_id].requested_question.question.key,
                kind=by_id[line.answer_id].kind,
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
                entered_by_id=by_id[line.answer_id].entered_by_id,
                entered_at=by_id[line.answer_id].entered_at,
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


def latest_run(group, period):
    return CalculationRun.objects.filter(group=group, period=period).first() if period else None


SUMMARY_KEYS = {(1, "direct"): "scope1", (2, "location_based"): "scope2_location", (2, "market_based"): "scope2_market"}


def summary(rows):
    """Totals in tonnes CO2e per scope and method, from stored result rows with status ok, and the count of open lines."""
    kg = {key: Decimal("0") for key in SUMMARY_KEYS.values()}
    missing = 0
    for row in rows:
        if row.status != "ok":
            missing += 1
            continue
        kg[SUMMARY_KEYS[(row.scope, row.method)]] += row.kg_co2e
    return {"tonnes": {key: value / 1000 for key, value in kg.items()}, "missing": missing}


def energy_summary(rows):
    """MWh per carrier and the renewable part, from stored energy rows with status ok."""
    total, renewable, per_carrier, missing = Decimal("0"), Decimal("0"), {}, 0
    for row in rows:
        if row.status != "ok":
            missing += 1
            continue
        total += row.mwh
        renewable += row.renewable_mwh
        per_carrier[row.carrier] = per_carrier.get(row.carrier, Decimal("0")) + row.mwh
    return {"total": total, "renewable": renewable, "per_carrier": sorted(per_carrier.items()), "missing": missing}
