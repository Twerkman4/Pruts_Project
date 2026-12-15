"""Calculation screens. Group roles see the whole group; entity roles see only their own entity."""


from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from access.policy import Action, current_period, decide, require
from core import numbers
from core.texts import t
from tenancy.models import Entity, ReportingGroup

from . import business_conduct as conduct
from . import consolidation, energy_mix, materials, pollution, services, substances, waste, water, workforce
from . import working_conditions as conditions
from .models import CalculationRun
from datarequests.services import request_for
from review.services import approved_run_id

NOT_DELIVERED = "–"  # a total without any delivered line (SPEC 5.7: empty is not 0)
SPECIAL_SOURCES = {"guarantees_of_origin", "supplier_factor"}


def fmt(value, places=3):
    return numbers.format_number(value, places)  # in the notation of the user (SPEC 5.7)


def _add_sources(entity, rows):
    """Step 53: each line links to the input it came from (the grid row or the scope 3 line) and shows the entity's
    explanation. The link and the text are read only; the numbers stay those of the run."""
    from datarequests.grid import topic_of

    for row in rows:
        r = row["r"]
        if r.spend_line_id:
            row["explanation"] = r.spend_line.reason
            row["source_url"] = f"{reverse('scope3:entity', args=[entity.id])}#line-{r.spend_line_id}"
        elif r.answer_id:
            a = r.answer
            row["explanation"] = a.reason
            key = f"{a.requested_question_id}-{a.site_id or 0}-{a.kind or '_'}"
            topic = topic_of(a.requested_question.question)
            row["source_url"] = f"{reverse('datarequests:topic', args=[entity.id, topic])}#row-{key}"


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


MIX_ORDER = ["total", "fossil", "coal", "petroleum", "natural_gas", "other_fossil", "purchased_fossil", "nuclear", "renewable",
             "renewable_production", "non_renewable_production"]


def _biogenic_view(s):
    """Biogenic CO2 (step 58) for the screen: tonnes in the notation of the user, or empty when not delivered."""
    return {"tonnes": fmt(s["tonnes"]) if s["tonnes"] is not None else "", "missing": s["missing"]}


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


def _accounts_view(group, emissions, scope):
    """The GHG account tree (step 46) for the chosen node of the entity tree: '' for the group (cons), u<id> for a
    sub-consolidation (cons) or e<id> for one entity. The group's rights were checked by the caller."""
    from tenancy.structure import entity_ids_in_units, tree

    from . import accounts

    choices = [("", group.cons_name, 0)]
    for r in tree(group):
        choices.append((f"u{r['unit'].id}", r["unit"].cons_name, r["depth"] + 1) if "unit" in r
                       else (f"e{r['entity'].id}", r["entity"].name, r["depth"] + 1))
    if scope not in {c[0] for c in choices}:
        scope = ""
    if scope.startswith("u"):
        ids = entity_ids_in_units(group, [int(scope[1:])])
        emissions = [r for r in emissions if r.entity_id in ids]
    elif scope.startswith("e"):
        emissions = [r for r in emissions if r.entity_id == int(scope[1:])]
    rows = [{"a": a, "tonnes": "–" if a.tonnes is None else fmt(a.tonnes, 3)} for a in accounts.build(emissions)]
    return {"account_rows": rows, "account_scope": scope, "account_choices": choices}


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
        "has_data_request": period is not None and request_for(period) is not None,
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
        context.update(_accounts_view(group, emissions, request.GET.get("scope", "")))
        context["biogenic"] = _biogenic_view(services.biogenic_summary(list(run.biogenic.all())))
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
            run.emissions.filter(entity=entity).select_related("site", "entered_by", "factor__library_version", "spend_line__spend_category",
                                                               "answer__requested_question__question")
        )
        energy = list(run.energy.filter(entity=entity).select_related("site", "entity"))
        from review.services import open_counts

        counts = open_counts(entity, period)
        scope_filter = request.GET.get("scope", "")
        if scope_filter in ("1", "2", "3"):  # drilldown from a total (step 53)
            emissions = [e for e in emissions if str(e.scope) == scope_filter]
        context["scope_filter"] = scope_filter
        rows = _rows(emissions)
        _add_sources(entity, rows)
        for row in rows:
            row["comments"] = counts.get(("result", row["r"].id), 0)
            row["target"] = f"result:{row['r'].id}"
        context["can_comment"] = bool(decide(request.user, Action.COMMENT, entity, period))
        context["approved_run_id"] = approved_run_id(period)
        context["biogenic"] = _biogenic_view(services.biogenic_summary(list(run.biogenic.filter(entity=entity))))
        totals = consolidation.totals(emissions, energy, energy_mix.supplier_sites(run))
        context.update({"summary": _summary_view(totals), "rows": rows,
                        "energy_rows": [{"r": e, "quantity": fmt(e.quantity), "mwh": fmt(e.mwh), "renewable": fmt(e.renewable_mwh)} for e in energy],
                        "mix": _mix_view(energy_mix.lines_of_run(run, entity))})
    return render(request, "calculations/entity.html", context)


# Water metrics (ESRS E3-4, step 23) ---------------------------------------------------------------------------------


def fmt_m3(value):
    return fmt(value, 2)  # m³ with two decimals, only for showing


def _water_view(t_):
    return {m: (fmt_m3(t_.totals[m]) if t_.totals[m] is not None else None) for m in water.METRICS}


def water_group(request, group_id):
    """Water metrics of the group, per sub-consolidation and entity. Calculated on the fly from the answers."""
    from datarequests.services import request_for
    from disclosures.services import water_stress_site_ids

    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.VIEW_GROUP, group)
    period = current_period(group)
    data_request = request_for(period) if period else None
    context = {"group": group, "period": period, "data_request": data_request, "metrics": water.METRICS, "datapoints": water.DATAPOINTS}
    if data_request:
        site_rows = water.sites(data_request, group.entities.all(), water_stress_site_ids(period))
        total = water.totals(site_rows)
        context.update({"total": _water_view(total), "open_sites": total.open_sites, "negative_sites": total.negative_sites,
                        "rows": [{**r, "values": _water_view(r["totals"])} for r in water.per_structure(group, site_rows)]})
    return render(request, "calculations/water_group.html", context)


def water_entity(request, entity_id):
    """Water metrics of one entity, per site. An entity user sees only their own entity (server-side check)."""
    from datarequests.services import request_for
    from disclosures.services import water_stress_site_ids

    entity = get_object_or_404(Entity.objects.select_related("group"), pk=entity_id)
    require(request.user, Action.VIEW_ENTITY_DATA, entity)
    period = current_period(entity.group)
    data_request = request_for(period) if period else None
    context = {"entity": entity, "period": period, "data_request": data_request, "metrics": water.METRICS, "datapoints": water.DATAPOINTS}
    if data_request:
        site_rows = water.sites(data_request, [entity], water_stress_site_ids(period))
        context.update({
            "total": _water_view(water.totals(site_rows)),
            "sites": [{"s": s, "values": {**{m: fmt_m3(v) for m, v in s.values.items()},
                                          "consumption": fmt_m3(s.consumption) if s.consumption is not None else None}} for s in site_rows],
        })
    return render(request, "calculations/water_entity.html", context)


def _dash(value, places):
    return None if value is None else fmt(value, places)


def _waste_summary(t_):
    """One row of the overview: total, the three shares and radioactive waste, formatted for showing only."""
    return {"total": _dash(t_.total, 3), **{g: _dash(t_.share(g), 1) for g in waste.GROUPS},
            "radioactive": _dash(t_.radioactive, 3)}


def _waste_detail(t_):
    """The cells in tonnes and the breakdowns of E5 paragraph 16 (c) to (e)."""
    return {
        "treatments": [{"key": tr, "group": next(g for g, ts in waste.GROUPS.items() if tr in ts),
                        "cells": [_dash(t_.cells[(h, tr)], 3) for h in waste.HAZARDS],
                        "tonnes": _dash(t_.tonnes(None, [tr]), 3), "share": _dash(t_.treatment_share(tr), 1)}
                       for tr in waste.TREATMENTS],
        "hazards": [{"key": h, "tonnes": _dash(t_.tonnes(h), 3),
                     "shares": [_dash(t_.share(g, h), 1) for g in waste.GROUPS]} for h in waste.HAZARDS],
    }


def _waste_context(entities_qs, period):
    from datarequests.services import request_for

    data_request = request_for(period) if period else None
    context = {"period": period, "data_request": data_request, "hazards": waste.HAZARDS, "groups": list(waste.GROUPS),
               "datapoints": waste.DATAPOINTS}
    rows = waste.entities(data_request, entities_qs) if data_request else []
    if data_request:
        total = waste.totals(rows)
        context.update({"total": _waste_summary(total), "detail": _waste_detail(total), "incomplete": total.incomplete})
    return context, rows


def waste_group(request, group_id):
    """Waste metrics of the group, per sub-consolidation and entity. Calculated on the fly from the answers."""
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.VIEW_GROUP, group)
    context, rows = _waste_context(group.entities.all(), current_period(group))
    context["group"] = group
    if context["data_request"]:
        context["rows"] = [{**r, "values": _waste_summary(r["totals"])} for r in waste.per_structure(group, rows)]
    return render(request, "calculations/waste_group.html", context)


def waste_entity(request, entity_id):
    """Waste metrics of one entity. An entity user sees only their own entity (server-side check)."""
    entity = get_object_or_404(Entity.objects.select_related("group"), pk=entity_id)
    require(request.user, Action.VIEW_ENTITY_DATA, entity)
    context, _ = _waste_context([entity], current_period(entity.group))
    context["entity"] = entity
    return render(request, "calculations/waste_entity.html", context)


def _materials_context(entities_qs, period):
    from datarequests.services import request_for
    from disclosures.services import key_materials

    data_request = request_for(period) if period else None
    context = {"period": period, "data_request": data_request, "datapoints": materials.DATAPOINTS}
    if data_request:
        listed = key_materials(period)
        rows = materials.values(data_request, entities_qs)
        t_ = materials.totals(listed, rows)
        context.update({
            "rows": [{"name": r.material.name, "raw_materials": r.material.raw_materials, "total": _dash(r.total, 3),
                      "share": _dash(r.share, 1), "secondary": _dash(r.secondary, 3), "secondary_share": _dash(r.secondary_share, 1)}
                     for r in t_.rows],
            "total": _dash(t_.total, 3), "secondary": _dash(t_.secondary, 3), "secondary_share": _dash(t_.secondary_share, 1),
            "problems": [{"entity": e, "material": m} for e, m in materials.problems(rows)],
            "names": {m.id: m.name for m in listed},
        })
    return context


def materials_group(request, group_id):
    """Key-material metrics of the group (E5-4). Calculated on the fly from the answers."""
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.VIEW_GROUP, group)
    context = _materials_context(group.entities.all(), current_period(group))
    context.update({"group": group, "entity_names": dict(group.entities.values_list("id", "name"))})
    return render(request, "calculations/materials.html", context)


def materials_entity(request, entity_id):
    """Key-material metrics of one entity. An entity user sees only their own entity (server-side check)."""
    entity = get_object_or_404(Entity.objects.select_related("group"), pk=entity_id)
    require(request.user, Action.VIEW_ENTITY_DATA, entity)
    context = _materials_context([entity], current_period(entity.group))
    context.update({"entity": entity, "entity_names": {entity.id: entity.name}})
    return render(request, "calculations/materials.html", context)


def _count(value):
    return None if value is None else fmt(value, 0)


def _workforce_summary(t_):
    """One row of the overview, formatted for showing only: counts as whole numbers, percentages to 0.1."""
    return {"employees": _count(t_.employees), "permanent": _count(t_.headcount(contract="permanent")),
            "temporary": _count(t_.headcount(contract="temporary")), "non_guaranteed": _count(t_.non_guaranteed),
            "non_employees": _count(t_.non_employees), "turnover": _dash(t_.turnover, 1),
            "bargaining": _dash(t_.bargaining, 1), "representatives": _dash(t_.representatives, 1)}


def _workforce_detail(t_, region_of=None):
    """Employees per gender and contract (S1-5 paragraph 20 (a) and (c)) and per country (paragraph 20 (b), S1-7)."""
    return {
        "genders": [{"key": g, "cells": [_count(t_.headcount(g, c)) for c in workforce.CONTRACTS], "total": _count(t_.headcount(g))}
                    for g in workforce.GENDERS],
        "contract_totals": [_count(t_.headcount(contract=c)) for c in workforce.CONTRACTS],
        "countries": [{"country": c["country"], "eea": c["eea"], "employees": _count(c["employees"]),
                       "bargaining": _dash(c["bargaining"], 1), "representatives": _dash(c["representatives"], 1),
                       "significant": c in t_.significant_countries()} for c in t_.countries()],
        # S1-7 by the EEA list (step 27f)
        "bargaining_in_eea": t_.bargaining_in_eea,
        "regions": [{"region": r["region"], "countries": ", ".join(r["countries"]), "bargaining": _dash(r["bargaining"], 1)}
                    for r in t_.regions(region_of or {})],
    }


def _workforce_context(entities_qs, period):
    from datarequests.services import request_for

    data_request = request_for(period) if period else None
    context = {"period": period, "data_request": data_request, "contracts": workforce.CONTRACTS,
               "metrics": ["employees", "permanent", "temporary", "non_guaranteed", "non_employees", "turnover", "bargaining",
                           "representatives"],
               "percent_metrics": ["turnover", "bargaining", "representatives"], "datapoints": workforce.DATAPOINTS}
    rows = workforce.entities(data_request, entities_qs) if data_request else []
    if data_request:
        total = workforce.totals(rows)
        from disclosures.services import country_regions

        context.update({"total": _workforce_summary(total), "detail": _workforce_detail(total, country_regions(period)),
                        "incomplete": total.incomplete,
                        "errors": total.errors})
        context.update(_conditions_context(data_request, entities_qs, rows, period))
    return context, rows


# How each metric of S1-8 to S1-16 is shown: (metric, unit text key or "", places). Step 27b.
CONDITION_METRICS = [
    ("below_wage", "percent", 1), ("disability", "percent", 1), ("reviews", "percent", 1), ("training", "hours", 1),
    ("hs_coverage", "percent", 1), ("fatal_accidents", "", 0), ("fatal_ill_health", "", 0), ("accidents", "", 0),
    ("accident_rate", "", 1), ("ill_health", "", 0), ("days_lost", "days", 0), ("family_leave", "percent", 1),
    ("pay_gap", "percent", 1), ("discrimination", "", 0), ("human_rights", "", 0), ("fines", "eur", 2),
]


def _conditions_values(t_):
    """The metrics of S1-8 to S1-16 of a selection of entities. Raw decimals; formatted in _conditions_rows."""
    return {
        "below_wage": t_.below_wage(), "disability": t_.disability(), "reviews": t_.reviews(), "training": t_.training(),
        "hs_coverage": t_.hs_coverage(), "fatal_accidents": t_.fatal_accidents(), "fatal_ill_health": t_.total("fatal_ill_health"),
        "accidents": t_.accidents(), "accident_rate": t_.accident_rate(), "ill_health": t_.total("ill_health"),
        "days_lost": t_.total("days_lost"), "family_leave": t_.family_leave(), "pay_gap": t_.pay_gap(),
        "discrimination": t_.total("discrimination"), "human_rights": t_.total("human_rights"), "fines": t_.fines(),
    }


def _conditions_rows(t_):
    values = _conditions_values(t_)
    return [{"metric": m, "value": _dash(values[m], places), "unit": unit, "datapoint": conditions.DATAPOINTS[m]}
            for m, unit, places in CONDITION_METRICS]


def _conditions_context(data_request, entities_qs, workforce_rows, period):
    rows = conditions.entities(data_request, entities_qs, workforce_rows, period)
    total = conditions.totals(rows)
    workers = [w for w in total.workers]
    return {
        "conditions": _conditions_rows(total),
        "conditions_workers": [{"worker": w, "rate": _dash(total.accident_rate(w), 1)} for w in workers],
        "conditions_countries": [{"country": c["country"], "below_wage": _dash(c["below_wage"], 1)} for c in total.countries()
                                 if c["below_wage"] is not None],
        "conditions_incomplete": total.incomplete, "conditions_errors": total.errors,
    }


def _group_conditions(period):
    """The group's own S1 figures: top management per gender (S1-8_02) and the remuneration ratio (S1-15_02)."""
    counts, highest, median = conditions.group_inputs(period)
    shares = conditions.top_management(counts)
    return {"top_management": [{"gender": g, "count": _count(counts[g]), "share": _dash(shares[g], 1)} for g in workforce.GENDERS],
            "remuneration_ratio": _dash(conditions.remuneration_ratio(highest, median), 1),
            "conditions_group_datapoints": {"top_management": conditions.DATAPOINTS["top_management"],
                                             "remuneration_ratio": conditions.DATAPOINTS["remuneration_ratio"]}}


def workforce_group(request, group_id):
    """Own workforce metrics of the group (S1-5 to S1-7), per sub-consolidation and entity. Calculated on the fly."""
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.VIEW_GROUP, group)
    context, rows = _workforce_context(group.entities.all(), current_period(group))
    context["group"] = group
    if context["data_request"]:
        context["rows"] = [{**r, "values": _workforce_summary(r["totals"])} for r in workforce.per_structure(group, rows)]
        context.update(_group_conditions(context["period"]))
    return render(request, "calculations/workforce_group.html", context)


def workforce_entity(request, entity_id):
    """Own workforce metrics of one entity. An entity user sees only their own entity (server-side check)."""
    entity = get_object_or_404(Entity.objects.select_related("group"), pk=entity_id)
    require(request.user, Action.VIEW_ENTITY_DATA, entity)
    context, _ = _workforce_context([entity], current_period(entity.group))
    context["entity"] = entity
    return render(request, "calculations/workforce_entity.html", context)


def _conduct_summary(t_):
    """One row of the business conduct overview (G1-4, G1-5, G1-6), formatted for showing only."""
    return {"convictions": _count(t_.total("convictions")), "fines": _dash(t_.fines(), 2),
            "contributions": _dash(t_.contributions(), 2), "within_terms": _dash(t_.within_terms(), 1),
            "proceedings": _count(t_.total("proceedings"))}


def _conduct_context(entities_qs, period):
    from datarequests.services import request_for

    data_request = request_for(period) if period else None
    context = {"period": period, "data_request": data_request, "metrics": list(conduct.DATAPOINTS),
               "datapoints": conduct.DATAPOINTS, "recipients": conduct.RECIPIENTS}
    rows = conduct.entities(data_request, entities_qs, period) if data_request else []
    if data_request:
        total = conduct.totals(rows)
        context.update({
            "total": _conduct_summary(total),
            "recipient_totals": [_dash(total.contributions(x), 2) for x in conduct.RECIPIENTS],
            "countries": [{"country": c["country"], "total": _dash(c["total"], 2),
                           "recipients": [_dash(c["recipients"][x], 2) for x in conduct.RECIPIENTS]}
                          for c in total.contributions_by_country()],
            "invoices": {"all": _count(total.invoices(conduct.ALL_INVOICES)), "within": _count(total.invoices(conduct.WITHIN_TERMS))},
            "incomplete": total.incomplete, "errors": total.errors,
        })
    return context, rows


def conduct_group(request, group_id):
    """Business conduct metrics of the group (G1-4 to G1-6), per sub-consolidation and entity. Calculated on the fly."""
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.VIEW_GROUP, group)
    context, rows = _conduct_context(group.entities.all(), current_period(group))
    context["group"] = group
    if context["data_request"]:
        context["rows"] = [{**r, "values": _conduct_summary(r["totals"])} for r in conduct.per_structure(group, rows)]
    return render(request, "calculations/business_conduct.html", context)


def conduct_entity(request, entity_id):
    """Business conduct metrics of one entity. An entity user sees only their own entity (server-side check)."""
    entity = get_object_or_404(Entity.objects.select_related("group"), pk=entity_id)
    require(request.user, Action.VIEW_ENTITY_DATA, entity)
    context, _ = _conduct_context([entity], current_period(entity.group))
    context["entity"] = entity
    return render(request, "calculations/business_conduct.html", context)


def _pollution_context(entities_qs, period):
    from datarequests.services import request_for
    from disclosures import pollutants as annex
    from disclosures.services import pollutants

    data_request = request_for(period) if period else None
    context = {"period": period, "data_request": data_request, "annex_verified": annex.load().verified,
               "hazard_classes_verified": annex.hazard_classes().verified}
    if data_request:
        t_ = pollution.totals(pollutants(period), pollution.values(data_request, entities_qs))
        s_ = substances.totals(substances.values(data_request, entities_qs))  # E2-5 (step 30b)

        def kg(row):
            return [_dash(v, 3) for v in row.values()]

        context.update({
            "soc": kg(s_.soc), "soc_actions": substances.SOC_ACTIONS, "used_actions": substances.USED_ACTIONS,
            "svhc": [{"id": h, "kg": kg(row)} for h, row in s_.svhc], "svhc_total": kg(s_.svhc_total),
            "used": [{"id": h, "kg": kg(row)} for h, row in s_.used], "used_total": kg(s_.used_total),
            "rows": [{"name": r.pollutant.name, "cas": r.pollutant.cas, "medium": r.pollutant.medium,
                      "own": r.pollutant.annex_row is None, "kg": _dash(r.kg, 3)} for r in t_.rows],
            "microplastics": [{"kind": k, "kg": _dash(v, 3)} for k, v in t_.microplastics.items()],
        })
    return context


def pollution_group(request, group_id):
    """Pollution metrics of the group (E2-4). Calculated on the fly from the answers."""
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.VIEW_GROUP, group)
    context = _pollution_context(group.entities.all(), current_period(group))
    context["group"] = group
    return render(request, "calculations/pollution.html", context)


def pollution_entity(request, entity_id):
    """Pollution metrics of one entity. An entity user sees only their own entity (server-side check)."""
    entity = get_object_or_404(Entity.objects.select_related("group"), pk=entity_id)
    require(request.user, Action.VIEW_ENTITY_DATA, entity)
    context = _pollution_context([entity], current_period(entity.group))
    context["entity"] = entity
    return render(request, "calculations/pollution.html", context)
