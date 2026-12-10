"""Calculation screens. Group roles see the whole group; entity roles see only their own entity."""


from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from access.policy import Action, current_period, decide, require
from core import numbers
from core.texts import t
from tenancy.models import Entity, ReportingGroup

from . import consolidation, energy_mix, services
from .models import CalculationRun
from review.services import approved_run_id

NOT_DELIVERED = "–"  # a total without any delivered line (SPEC 5.7: empty is not 0)
SPECIAL_SOURCES = {"guarantees_of_origin", "supplier_factor"}


def fmt(value, places=3):
    return numbers.format_number(value, places)  # in the notation of the user (SPEC 5.7)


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


def _summary_view(t):
    """Formatted totals for the screen. The numbers come from consolidation.totals()."""
    s, e = t.emissions, t.energy

    def tonnes(key):  # no ok line: not delivered, shown as a dash and never as 0
        return fmt(s["tonnes"][key]) if s["lines"][key] else NOT_DELIVERED

    return {
        "scope1": tonnes("scope1"),
        "scope2_location": tonnes("scope2_location"),
        "scope2_market": tonnes("scope2_market"),
        "scope3": tonnes("scope3"),
        "missing": s["missing"],
        "energy_total": fmt(e["total"]) if e["per_carrier"] else NOT_DELIVERED,
        "energy_renewable": fmt(e["renewable"]) if e["per_carrier"] else NOT_DELIVERED,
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
        "incomplete": bool(mix.open),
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
        energy = list(run.energy.select_related("site", "entity"))
        supplier = energy_mix.supplier_sites(run)
        per_entity = [{**row, "summary": _summary_view(row["totals"])}
                      for row in consolidation.per_structure(group, emissions, energy, run, supplier)]
        by_category = services.scope3_by_category(emissions)
        scope3_rows = [
            {"number": n, "tonnes": fmt(v["tonnes"]), "missing": v["missing"]} for n, v in sorted(by_category.items())
        ]
        context.update({"summary": _summary_view(consolidation.totals(emissions, energy, supplier)), "per_entity": per_entity, "scope3_rows": scope3_rows,
                        "open_rows": _rows([r for r in emissions if r.status != "ok"]),
                        "mix": _mix_view(energy_mix.lines_of_run(run))})
    return render(request, "calculations/overview.html", context)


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
        energy = list(run.energy.filter(entity=entity).select_related("site", "entity"))
        from review.services import open_counts

        counts = open_counts(entity, period)
        rows = _rows(emissions)
        for row in rows:
            row["comments"] = counts.get(("result", row["r"].id), 0)
            row["target"] = f"result:{row['r'].id}"
        context["can_comment"] = bool(decide(request.user, Action.COMMENT, entity, period))
        context["approved_run_id"] = approved_run_id(period)
        totals = consolidation.totals(emissions, energy, energy_mix.supplier_sites(run))
        context.update({"summary": _summary_view(totals), "rows": rows,
                        "energy_rows": [{"r": e, "quantity": fmt(e.quantity), "mwh": fmt(e.mwh), "renewable": fmt(e.renewable_mwh)} for e in energy],
                        "mix": _mix_view(energy_mix.lines_of_run(run, entity))})
    return render(request, "calculations/entity.html", context)
