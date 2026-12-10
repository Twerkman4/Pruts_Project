"""Calculation screens. Group roles see the whole group; entity roles see only their own entity."""

from decimal import ROUND_HALF_UP, Decimal

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from access.policy import Action, current_period, decide, require
from core.texts import t
from tenancy.models import Entity, ReportingGroup

from . import energy_mix, services
from .models import CalculationRun
from review.services import approved_run_id

SPECIAL_SOURCES = {"guarantees_of_origin", "supplier_factor"}


def fmt(value, places=3):
    if value is None:
        return ""
    return f"{value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP):,}"


def _rows(emissions):
    rows = []
    for r in emissions:
        rows.append(
            {
                "r": r,
                "quantity": fmt(r.quantity, 3),
                "factor": fmt(r.factor_value, 6) if r.factor_value is not None else "",
                "source": t(f"calc.source.{r.factor_source}") if r.factor_source in SPECIAL_SOURCES else r.factor_source,
                "tonnes": fmt(r.kg_co2e / 1000, 3) if r.kg_co2e is not None else "",
                "rate": fmt(r.exchange_rate, 6) if r.exchange_rate is not None else "",
                "usd": fmt(r.amount_usd, 2) if r.amount_usd is not None else "",
                "number": str(r.scope3_category) if r.scope3_category else "",
            }
        )
    return rows


def _summary_view(emissions, energy):
    s = services.summary(emissions)
    e = services.energy_summary(energy)
    return {
        "scope1": fmt(s["tonnes"]["scope1"]),
        "scope2_location": fmt(s["tonnes"]["scope2_location"]),
        "scope2_market": fmt(s["tonnes"]["scope2_market"]),
        "scope3": fmt(s["tonnes"]["scope3"]),
        "missing": s["missing"],
        "energy_total": fmt(e["total"]),
        "energy_renewable": fmt(e["renewable"]),
        "energy_carriers": [(c, fmt(v)) for c, v in e["per_carrier"]],
        "energy_missing": e["missing"],
    }


MIX_ORDER = ["total", "fossil", "petroleum", "natural_gas", "purchased_fossil", "nuclear", "renewable", "renewable_production"]


def _mix_view(lines):
    """ESRS E1-7 energy mix, one row per datapoint, and the lines the tool cannot split."""
    mix = energy_mix.calculate(lines)
    return {
        "rows": [{"key": k, "datapoint": energy_mix.DATAPOINTS[k], "mwh": fmt(mix.totals[k])} for k in MIX_ORDER],
        "open": [{"reason": r, "carrier": c, "mwh": fmt(m)} for r, c, m in mix.open],
        "source": energy_mix.residual_mixes()[1],
    }


def _run(group, period, run_id):
    if run_id:
        return get_object_or_404(CalculationRun, pk=run_id, group=group)
    return services.latest_run(group, period)


def overview(request, group_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.VIEW_GROUP, group)
    period = current_period(group)
    run = _run(group, period, request.GET.get("run"))
    context = {
        "group": group,
        "period": period,
        "run": run,
        "approved_run_id": approved_run_id(period) if period else None,
        "runs": CalculationRun.objects.filter(group=group).select_related("started_by")[:20],
        "can_run": bool(decide(request.user, Action.RUN_CALCULATION, group)) and period is not None,
    }
    if run:
        emissions = list(run.emissions.select_related("entity", "spend_line__spend_category"))
        energy = list(run.energy.all())
        per_entity = _per_structure(group, emissions, energy, run)
        by_category = services.scope3_by_category(emissions)
        scope3_rows = [
            {"number": n, "tonnes": fmt(v["tonnes"]), "missing": v["missing"]} for n, v in sorted(by_category.items())
        ]
        context.update({"summary": _summary_view(emissions, energy), "per_entity": per_entity, "scope3_rows": scope3_rows,
                        "open_rows": _rows([r for r in emissions if r.status != "ok"]),
                        "mix": _mix_view(energy_mix.lines_of_run(run))})
    return render(request, "calculations/overview.html", context)


def _per_structure(group, emissions, energy, run):
    """Rows in the order of the consolidation tree (SPEC 5.1): each sub-consolidation with the sum of every
    entity under it, then its entities. Sums are made by the same summary code as the group total."""
    from tenancy.structure import descendant_unit_ids, tree

    with_results = {r.entity_id for r in emissions}
    rows = []
    for row in tree(group, group.entities.filter(id__in=with_results).order_by("name")):
        if "unit" in row:
            unit_ids = descendant_unit_ids(row["unit"])
            ids = set(group.entities.filter(unit_id__in=unit_ids, id__in=with_results).values_list("id", flat=True))
            if not ids:
                continue
            rows.append({"unit": row["unit"], "depth": row["depth"],
                         "summary": _summary_view([r for r in emissions if r.entity_id in ids], [e for e in energy if e.entity_id in ids])})
        else:
            entity = row["entity"]
            rows.append({"entity": entity, "depth": row["depth"], "submitted": entity.id in run.submitted_entities,
                         "summary": _summary_view([r for r in emissions if r.entity_id == entity.id],
                                                  [e for e in energy if e.entity_id == entity.id])})
    return rows


@require_POST
def start(request, group_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.RUN_CALCULATION, group)
    try:
        services.run_calculation(request.user, group)
        messages.success(request, t("calc.run_done"))
    except services.CalculationError as exc:
        messages.error(request, t(str(exc)))
    return redirect("calculations:overview", group_id=group.id)


def entity_results(request, entity_id):
    entity = get_object_or_404(Entity.objects.select_related("group"), pk=entity_id)
    require(request.user, Action.VIEW_ENTITY_DATA, entity)
    period = current_period(entity.group)
    run = services.latest_run(entity.group, period)
    context = {"entity": entity, "period": period, "run": run}
    if run:
        emissions = list(
            run.emissions.filter(entity=entity).select_related("site", "entered_by", "factor__library_version", "spend_line__spend_category")
        )
        energy = list(run.energy.filter(entity=entity).select_related("site"))
        from review.services import open_counts

        counts = open_counts(entity, period)
        rows = _rows(emissions)
        for row in rows:
            row["comments"] = counts.get(("result", row["r"].id), 0)
            row["target"] = f"result:{row['r'].id}"
        context["can_comment"] = bool(decide(request.user, Action.COMMENT, entity, period))
        context["approved_run_id"] = approved_run_id(period)
        context.update({"summary": _summary_view(emissions, energy), "rows": rows,
                        "energy_rows": [{"r": e, "quantity": fmt(e.quantity), "mwh": fmt(e.mwh), "renewable": fmt(e.renewable_mwh)} for e in energy],
                        "mix": _mix_view(energy_mix.lines_of_run(run, entity))})
    return render(request, "calculations/entity.html", context)
