"""Group disclosure screens per topic (E1 to E5). Every view asks the central access policy; services check again before changing anything."""

from decimal import Decimal

from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from access.policy import Action as Do, current_period
from access.policy import decide, require
from core.forms import ReasonForm
from core.texts import t
from tenancy.models import PeriodStatus, ReportingGroup, ReportingPeriod

from . import reference, services, structure
from .forms import ActionForm, NarrativeForm, NoItemsForm, PolicyForm, SwitchForm, TargetForm, TargetValueForm
from .models import Action, DisclosureSection, Policy, Target, TargetValue

KINDS = {
    "policies": {"model": Policy, "form": PolicyForm, "gdr": "GDR-P"},
    "actions": {"model": Action, "form": ActionForm, "gdr": "GDR-A"},
    "targets": {"model": Target, "form": TargetForm, "gdr": "GDR-T"},
}
NO_ITEMS_DATAPOINT = {"policies": structure.NO_POLICIES, "actions": structure.NO_ACTIONS, "targets": structure.NO_TARGETS}


def _period(group, period_id=None):
    periods = group.periods.order_by("-start_date")
    if period_id:
        return get_object_or_404(periods, pk=period_id)
    return current_period(group) or periods.first()  # the period of the top bar (SPEC 8)


def _section_or_404(request, group_id, period_id, action=Do.VIEW_DISCLOSURE, topic="E1"):
    if topic not in structure.SECTION_TOPICS:
        raise Http404
    group = get_object_or_404(ReportingGroup, pk=group_id)
    period = get_object_or_404(ReportingPeriod, pk=period_id, group=group)
    require(request.user, action, group, period, topic=topic)
    return group, period, get_object_or_404(DisclosureSection, period=period, topic_code=topic)


def _rights(user, group, period, topic="E1"):
    return {
        "can_edit": bool(decide(user, Do.EDIT_DISCLOSURE, group, period, topic=topic)),
        "can_approve": bool(decide(user, Do.APPROVE_DISCLOSURE, group, period, topic=topic)),
        "can_reopen": bool(decide(user, Do.REOPEN_DISCLOSURE, group, period, topic=topic)),
        "topic": topic,
    }


def _overview_url(group, period, topic="E1"):
    return f"{reverse('disclosures:overview', args=[group.id, topic])}?period={period.id}"


def _error(request, exc):
    messages.error(request, t(str(exc)))


def overview(request, group_id, topic="E1"):
    if topic not in structure.SECTION_TOPICS:
        raise Http404
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Do.VIEW_DISCLOSURE, group, topic=topic)
    period = _period(group, request.GET.get("period"))
    context = {"group": group, "period": period, "periods": group.periods.order_by("-start_date"), "topic": topic}
    if period:
        status = services.topic_status(period, topic)
        section = services.section_for(period, topic)
        context.update(_rights(request.user, group, period, topic))
        context.update({"status": status, "section": section})
        if section:
            ref = reference.for_period(period)
            switches = [
                {"name": s, "value": getattr(section, s), "form": SwitchForm(initial={"switch": s, "value": _yes_no(getattr(section, s))})}
                for s in structure.switches_for(topic)
                if structure.switch_applies(s, section)
            ]
            context.update(
                {
                    "switches": switches,
                    "requirements": [{"code": c, "title": _title(ref, c)} for c in structure.narrative_for(topic)],
                    "lists": [
                        {"kind": k, "code": _code(topic, k), "title": _title(ref, _code(topic, k)), "count": getattr(section, k).count(),
                         "reason": getattr(section, f"no_{k}_reason")}
                        for k, v in KINDS.items() if topic != structure.GENERAL  # ESRS 2: no policies, actions, targets
                    ],
                    "derived": _derived(period) if topic == structure.GENERAL else [],
                    "problems": services.problems(section),
                    "reason_form": ReasonForm(),
                    "phase_in_column": _phase_in_column(period),
                }
            )
    return render(request, "disclosures/overview.html", context)


def _items_page(topic):
    """ESRS 2 has no policies, actions or targets (step 43)."""
    if topic == structure.GENERAL:
        raise Http404


def _derived(period):
    from .esrs2 import derived

    return derived(period)


def _phase_in_column(period):
    from esrs.services import group_column

    return group_column(period)


def _yes_no(value):
    return "" if value is None else ("yes" if value else "no")


@require_POST
def start(request, group_id, period_id, topic="E1"):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    period = get_object_or_404(ReportingPeriod, pk=period_id, group=group)
    require(request.user, Do.EDIT_DISCLOSURE, group, period, topic=topic)
    try:
        services.start_section(request.user, group, period, topic)
        messages.success(request, t("disclosures.started"))
    except services.DisclosureError as exc:
        _error(request, exc)
    return redirect(_overview_url(group, period, topic))


@require_POST
def switch(request, group_id, period_id, topic="E1"):
    group, period, section = _section_or_404(request, group_id, period_id, Do.EDIT_DISCLOSURE, topic=topic)
    form = SwitchForm(data=request.POST)
    if form.is_valid():
        value = {"yes": True, "no": False}.get(form.cleaned_data["value"])
        try:
            services.set_switch(request.user, section, form.cleaned_data["switch"], value)
            messages.success(request, t("disclosures.saved"))
        except services.DisclosureError as exc:
            _error(request, exc)
    else:
        messages.error(request, t("disclosures.error.invalid"))
    return redirect(_overview_url(group, period, topic))


def narrative(request, group_id, period_id, code, topic="E1"):
    group, period, section = _section_or_404(request, group_id, period_id, topic=topic)
    requirement = structure.narrative_for(topic).get(code)
    if requirement is None:
        raise Http404
    ref = reference.for_period(period)
    status = services.topic_status(period, topic)
    rights = _rights(request.user, group, period, topic)

    def build(data=None):
        return NarrativeForm(
            data,
            section=section,
            requirement=requirement,
            ref=ref,
            answers={(a.datapoint_id, a.part): a for a in section.answers.all()},
            risks=status.risks,
            classifications=dict(section.risk_classifications.values_list("iro_id", "risk_type")),
        )

    form = build(request.POST if request.method == "POST" else None)
    if request.method == "POST":
        require(request.user, Do.EDIT_DISCLOSURE, group, period, topic=topic)
        if form.is_valid():
            try:
                _save_narrative(request.user, section, form, status)
                messages.success(request, t("disclosures.saved"))
                return redirect("disclosures:narrative", group_id=group.id, period_id=period.id, topic=topic, code=code)
            except services.DisclosureError as exc:
                form.add_error(None, t(str(exc)))
    from esrs.services import omitted_ids

    omitted = omitted_ids(period)
    return render(
        request,
        "disclosures/narrative.html",
        {
            "group": group, "period": period, "section": section, "code": code, "title": _title(ref, code), "form": form,
            "rows": [{**r, "phase_in": services.phase_in_for(r["dp"], section), "omitted": r["dp"]["id"] in omitted}
                     for r in form.bound_rows()], "paragraphs": _paragraphs(ref, [r["dp"]["paragraph_key"] for r in form.rows]),
            "hidden_by_switch": [a.datapoint_id for a in requirement.asks if not structure.applies(a, section)], **rights,
        },
    )


def _paragraphs(ref, keys):
    seen = []
    for key in keys:
        if key not in seen:
            seen.append(key)
    return [{"key": k, **_paragraph(ref, k)} for k in seen]


def _paragraph(ref, key):
    """The official text: from the E1 and GDR reference file, else from the datapoint catalogue (E2 to E5)."""
    try:
        return ref.paragraph(key)
    except KeyError:
        from esrs.catalogue import load

        return load().paragraph(key)


def _title(ref, code):
    try:
        return ref.title(code)
    except KeyError:
        from esrs.catalogue import load

        for topic in load().topics:
            for dr in topic["disclosure_requirements"]:
                if dr["code"] == code:
                    return dr["title"]
        raise


def _code(topic, kind):
    """The disclosure requirement of policies, actions or targets in a topic, e.g. E3-1, E3-2, E3-3; E4 starts at E4-2."""
    return structure.ITEM_REQUIREMENTS[topic][kind]


def _save_narrative(user, section, form, status):
    from django.db import transaction

    with transaction.atomic():
        for row in form.rows:
            ask = row["ask"]
            if ask.kind == structure.CLASSIFICATION:
                for iro in status.risks:
                    services.classify_risk(user, section, iro, form.cleaned_data.get(f"risk__{iro.pk}") or "")
                continue
            for part in row["parts"]:
                prefix = f"{ask.datapoint_id}__{part['part']}"
                value = form.cleaned_data.get(f"{prefix}__value")
                kwargs = {"not_applicable": form.cleaned_data.get(f"{prefix}__na"), "reason": form.cleaned_data.get(f"{prefix}__reason")}
                kind = structure.part_kind(ask, part["part"])
                if kind in (structure.AMOUNT, structure.PERCENT):
                    kwargs["amount"] = value
                elif kind == structure.COUNT:
                    kwargs["amount"] = None if value is None else Decimal(value)
                elif kind == structure.YEAR:
                    kwargs["year"] = value
                else:
                    kwargs["text"] = value or ""
                services.save_answer(user, section, ask.datapoint_id, part["part"], **kwargs)


def item_list(request, group_id, period_id, kind, topic="E1"):
    _items_page(topic)
    group, period, section = _section_or_404(request, group_id, period_id, topic=topic)
    spec = KINDS.get(kind)
    if spec is None:
        raise Http404
    ref = reference.for_period(period)
    items = list(getattr(section, kind).all())
    if kind == "targets":
        items = [{"obj": x, "progress": services.progress(x, period)} for x in items]
    else:
        items = [{"obj": x} for x in items]
    paragraph_keys = structure.ITEM_PARAGRAPHS[topic][kind]
    return render(
        request,
        "disclosures/items.html",
        {
            "group": group, "period": period, "section": section, "kind": kind, "code": _code(topic, kind), "title": _title(ref, _code(topic, kind)),
            "items": items, "no_items_form": NoItemsForm(initial={"reason": getattr(section, f"no_{kind}_reason")}),
            "no_items_datapoint": NO_ITEMS_DATAPOINT[kind], "paragraphs": _paragraphs(ref, paragraph_keys),
            **_rights(request.user, group, period, topic),
        },
    )


@require_POST
def no_items(request, group_id, period_id, kind, topic="E1"):
    _items_page(topic)
    group, period, section = _section_or_404(request, group_id, period_id, Do.EDIT_DISCLOSURE, topic=topic)
    if kind not in KINDS:
        raise Http404
    form = NoItemsForm(data=request.POST)
    if form.is_valid():
        try:
            services.set_no_items_reason(request.user, section, kind, form.cleaned_data["reason"])
            messages.success(request, t("disclosures.saved"))
        except services.DisclosureError as exc:
            _error(request, exc)
    return redirect("disclosures:items", group_id=group.id, period_id=period.id, topic=topic, kind=kind)


def item_edit(request, group_id, period_id, kind, item_id=None, topic="E1"):
    _items_page(topic)
    group, period, section = _section_or_404(request, group_id, period_id, topic=topic)
    spec = KINDS.get(kind)
    if spec is None:
        raise Http404
    instance = get_object_or_404(spec["model"], pk=item_id, section=section) if item_id else None
    rights = _rights(request.user, group, period, topic)
    if request.method == "POST" or instance is None:
        require(request.user, Do.EDIT_DISCLOSURE, group, period, topic=topic)
    status = services.topic_status(period, topic)
    form = spec["form"](request.POST or None, instance=instance, section=section, status=status)
    if request.method == "POST" and form.is_valid():
        try:
            saved = services.save_item(request.user, section, spec["model"], form.values(), form.links(), instance=instance)
            messages.success(request, t("disclosures.saved"))
            if kind == "targets":
                return redirect("disclosures:target", group_id=group.id, period_id=period.id, topic=topic, item_id=saved.pk)
            return redirect("disclosures:items", group_id=group.id, period_id=period.id, topic=topic, kind=kind)
        except services.DisclosureError as exc:
            form.add_error(None, t(str(exc)))
    if instance is not None and not rights["can_edit"]:
        for field in form.fields.values():
            field.disabled = True
    return render(
        request,
        "disclosures/item_form.html",
        {"group": group, "period": period, "section": section, "kind": kind, "code": _code(topic, kind), "item": instance, "form": form, **rights},
    )


@require_POST
def item_delete(request, group_id, period_id, kind, item_id, topic="E1"):
    _items_page(topic)
    group, period, section = _section_or_404(request, group_id, period_id, Do.EDIT_DISCLOSURE, topic=topic)
    spec = KINDS.get(kind)
    if spec is None:
        raise Http404
    obj = get_object_or_404(spec["model"], pk=item_id, section=section)
    try:
        services.delete_item(request.user, obj)
        messages.success(request, t("disclosures.deleted"))
    except services.DisclosureError as exc:
        _error(request, exc)
    return redirect("disclosures:items", group_id=group.id, period_id=period.id, topic=topic, kind=kind)


def target(request, group_id, period_id, item_id, topic="E1"):
    _items_page(topic)
    group, period, section = _section_or_404(request, group_id, period_id, topic=topic)
    obj = get_object_or_404(Target, pk=item_id, section=section)
    form = TargetValueForm(request.POST or None)
    if request.method == "POST":
        require(request.user, Do.EDIT_DISCLOSURE, group, period, topic=topic)
        if form.is_valid():
            try:
                services.add_target_value(request.user, obj, **form.cleaned_data)
                messages.success(request, t("disclosures.saved"))
                return redirect("disclosures:target", group_id=group.id, period_id=period.id, topic=topic, item_id=obj.pk)
            except services.DisclosureError as exc:
                form.add_error(None, t(str(exc)))
    return render(
        request,
        "disclosures/target.html",
        {
            "group": group, "period": period, "section": section, "target": obj, "values": obj.values.all(), "form": form,
            "progress": services.progress(obj, period), "value_datapoints": structure.VALUE_DATAPOINTS, **_rights(request.user, group, period, topic),
        },
    )


@require_POST
def baseline_from_approval(request, group_id, period_id, item_id, topic="E1"):
    _items_page(topic)
    group, period, section = _section_or_404(request, group_id, period_id, Do.EDIT_DISCLOSURE, topic=topic)
    obj = get_object_or_404(Target, pk=item_id, section=section)
    try:
        services.baseline_from_approved_figures(request.user, obj)
        messages.success(request, t("disclosures.saved"))
    except services.DisclosureError as exc:
        _error(request, exc)
    return redirect("disclosures:target", group_id=group.id, period_id=period.id, topic=topic, item_id=obj.pk)


@require_POST
def value_delete(request, group_id, period_id, value_id, topic="E1"):
    _items_page(topic)
    group, period, section = _section_or_404(request, group_id, period_id, Do.EDIT_DISCLOSURE, topic=topic)
    value = get_object_or_404(TargetValue, pk=value_id, target__section=section)
    target_id = value.target_id
    try:
        services.delete_target_value(request.user, value)
        messages.success(request, t("disclosures.deleted"))
    except services.DisclosureError as exc:
        _error(request, exc)
    return redirect("disclosures:target", group_id=group.id, period_id=period.id, topic=topic, item_id=target_id)


@require_POST
def approve(request, group_id, period_id, topic="E1"):
    group, period, section = _section_or_404(request, group_id, period_id, Do.APPROVE_DISCLOSURE, topic=topic)
    try:
        services.approve(request.user, section)
        messages.success(request, t("disclosures.approved"))
    except services.DisclosureError as exc:
        _error(request, exc)
    return redirect(_overview_url(group, period, topic))


@require_POST
def reopen(request, group_id, period_id, topic="E1"):
    group, period, section = _section_or_404(request, group_id, period_id, Do.REOPEN_DISCLOSURE, topic=topic)
    form = ReasonForm(data=request.POST)
    if not form.is_valid():
        messages.error(request, t("submission.error.reason_required"))
        return redirect(_overview_url(group, period, topic))
    services.reopen(request.user, section, form.cleaned_data["reason"])
    messages.success(request, t("disclosures.reopened"))
    return redirect(_overview_url(group, period, topic))


def water_stress(request, group_id, period_id, topic="E3"):
    """E3 only: the group admin marks each site as in an area with water stress or not, with the basis (step 23)."""
    if topic != services.WATER:
        raise Http404
    group, period, section = _section_or_404(request, group_id, period_id, topic=topic)
    rights = _rights(request.user, group, period, topic)
    if request.method == "POST":
        require(request.user, Do.EDIT_DISCLOSURE, group, period, topic=topic)
        from datarequests.models import Site

        site = get_object_or_404(Site, pk=request.POST.get("site"), entity__group=group)
        in_area = {"yes": True, "no": False}.get(request.POST.get("in_area"))
        try:
            services.set_water_stress(request.user, section, site, in_area, request.POST.get("basis", ""))
            messages.success(request, t("disclosures.saved"))
        except services.DisclosureError as exc:
            _error(request, exc)
        return redirect("disclosures:water_stress", group_id=group.id, period_id=period.id, topic=topic)
    rows = [{"site": site, "mark": mark} for site, mark in services.water_stress_sites(section)]
    return render(request, "disclosures/water_stress.html", {
        "group": group, "period": period, "section": section, "rows": rows,
        "paragraphs": _paragraphs(reference.for_period(period), ["E3.11", "E3.13", "E3.16"]), **rights,
    })


def regions(request, group_id, period_id, topic="S1"):
    """S1 only: the group admin gives each country outside the EEA a region (S1-7 paragraph 24 (c), step 27f)."""
    if topic != services.WORKFORCE:
        raise Http404
    group, period, section = _section_or_404(request, group_id, period_id, topic=topic)
    rights = _rights(request.user, group, period, topic)
    countries = services.non_eea_countries(group)
    if request.method == "POST":
        require(request.user, Do.EDIT_DISCLOSURE, group, period, topic=topic)
        try:
            from django.db import transaction

            with transaction.atomic():
                for country in countries:
                    services.set_country_region(request.user, section, country, request.POST.get(f"region-{country}", ""))
            messages.success(request, t("disclosures.saved"))
        except services.DisclosureError as exc:
            _error(request, exc)
        return redirect("disclosures:regions", group_id=group.id, period_id=period.id, topic=topic)
    chosen = services.country_regions(period)
    return render(request, "disclosures/regions.html", {
        "group": group, "period": period, "section": section,
        "rows": [{"country": c, "region": chosen.get(c, "")} for c in countries],
        "paragraphs": _paragraphs(reference.for_period(period), ["S1.24"]), **rights,
    })


def key_materials(request, group_id, period_id, topic="E5"):
    """E5 only: the group admin lists the key materials (E5 paragraph 13 (a)); entities give their weight (step 24b)."""
    if topic != services.CIRCULAR:
        raise Http404
    group, period, section = _section_or_404(request, group_id, period_id, topic=topic)
    rights = _rights(request.user, group, period, topic)
    if request.method == "POST":
        require(request.user, Do.EDIT_DISCLOSURE, group, period, topic=topic)
        material = None
        if request.POST.get("material"):
            material = get_object_or_404(section.key_materials, pk=request.POST.get("material"))
        try:
            if request.POST.get("delete") and material is not None:
                services.delete_key_material(request.user, section, material)
            else:
                services.save_key_material(request.user, section, request.POST.get("name", ""), request.POST.get("description", ""),
                                           request.POST.get("raw_materials", ""), material=material)
            messages.success(request, t("disclosures.saved"))
        except services.DisclosureError as exc:
            _error(request, exc)
        return redirect("disclosures:key_materials", group_id=group.id, period_id=period.id, topic=topic)
    return render(request, "disclosures/key_materials.html", {
        "group": group, "period": period, "section": section, "materials": section.key_materials.all(),
        "paragraphs": _paragraphs(reference.for_period(period), ["E5.13"]), **rights,
    })


def key_products(request, group_id, period_id, topic="E5"):
    """E5 only: the group admin lists the key products with durability, repairability and the weights for the designed
    recyclability rates (E5 paragraph 15, step 24c)."""
    from calculations.materials import recyclability

    if topic != services.CIRCULAR:
        raise Http404
    group, period, section = _section_or_404(request, group_id, period_id, topic=topic)
    rights = _rights(request.user, group, period, topic)
    if request.method == "POST":
        require(request.user, Do.EDIT_DISCLOSURE, group, period, topic=topic)
        product = None
        if request.POST.get("product"):
            product = get_object_or_404(section.key_products, pk=request.POST.get("product"))
        try:
            if request.POST.get("delete") and product is not None:
                services.delete_key_product(request.user, section, product)
            else:
                services.save_key_product(
                    request.user, section, request.POST.get("name", ""),
                    {k: request.POST.get(k, "") for k in services.PRODUCT_TEXTS},
                    {k: request.POST.get(k, "") for k in services.PRODUCT_WEIGHTS}, product=product)
            messages.success(request, t("disclosures.saved"))
        except services.DisclosureError as exc:
            _error(request, exc)
        return redirect("disclosures:key_products", group_id=group.id, period_id=period.id, topic=topic)
    rows = [{"p": p, "rates": recyclability(p)} for p in section.key_products.all()]
    return render(request, "disclosures/key_products.html", {
        "group": group, "period": period, "section": section, "rows": rows,
        "paragraphs": _paragraphs(reference.for_period(period), ["E5.15"]), **rights,
    })


def biodiversity(request, group_id, period_id, topic="E4"):
    """E4 only: the group admin lists the locations of its material E4 IROs in the own operations, with the
    biodiversity-sensitive areas and activities (E4 paragraph 19), and its own metrics (paragraph 20). Step 31."""
    from datarequests.models import Site

    if topic != services.BIODIVERSITY:
        raise Http404
    group, period, section = _section_or_404(request, group_id, period_id, topic=topic)
    rights = _rights(request.user, group, period, topic)
    status = services.topic_status(period, topic)
    iros = services.biodiversity_iros(status)
    sites = list(Site.objects.filter(entity__group=group, is_active=True).select_related("entity").order_by("entity__name", "name"))
    if request.method == "POST":
        require(request.user, Do.EDIT_DISCLOSURE, group, period, topic=topic)
        post = request.POST
        try:
            if post.get("list") == "metric":
                metric = get_object_or_404(section.biodiversity_metrics, pk=post["metric"]) if post.get("metric") else None
                if post.get("delete") and metric is not None:
                    services.delete_biodiversity_metric(request.user, section, metric)
                else:
                    services.save_biodiversity_metric(request.user, section, post.get("name", ""), post.get("unit", ""),
                                                      post.get("value", ""), post.get("method", ""), metric=metric)
            else:
                location = get_object_or_404(section.biodiversity_locations, pk=post["location"]) if post.get("location") else None
                if post.get("delete") and location is not None:
                    services.delete_biodiversity_location(request.user, section, location)
                else:
                    site = next((x for x in sites if str(x.pk) == post.get("site")), None)
                    iro = next((i for i in iros if str(i.pk) == post.get("iro")), None)
                    services.save_biodiversity_location(request.user, section, site, iro, post.get("sensitive_area", ""),
                                                        post.get("area_type", ""), post.get("activity", ""), location=location)
            messages.success(request, t("disclosures.saved"))
        except services.DisclosureError as exc:
            _error(request, exc)
        return redirect("disclosures:biodiversity", group_id=group.id, period_id=period.id, topic=topic)
    return render(request, "disclosures/biodiversity.html", {
        "group": group, "period": period, "section": section, "sites": sites, "iros": iros,
        "locations": section.biodiversity_locations.select_related("site__entity", "iro__item__sub_topic"),
        "metrics": section.biodiversity_metrics.all(),
        "paragraphs": _paragraphs(reference.for_period(period), ["E4.19", "E4.20"]), **rights,
    })


def supplier_categories(request, group_id, period_id, topic="G1"):
    """G1 only: the group admin lists the main categories of suppliers with the standard payment terms in days and,
    when different, the terms for SME suppliers (G1 paragraph 18 (a), step 28a)."""
    if topic != services.BUSINESS_CONDUCT:
        raise Http404
    group, period, section = _section_or_404(request, group_id, period_id, topic=topic)
    rights = _rights(request.user, group, period, topic)
    if request.method == "POST":
        require(request.user, Do.EDIT_DISCLOSURE, group, period, topic=topic)
        category = None
        if request.POST.get("category"):
            category = get_object_or_404(section.supplier_categories, pk=request.POST.get("category"))
        try:
            if request.POST.get("delete") and category is not None:
                services.delete_supplier_category(request.user, section, category)
            else:
                services.save_supplier_category(request.user, section, request.POST.get("name", ""),
                                                request.POST.get("standard_days", ""), request.POST.get("sme_days", ""),
                                                category=category)
            messages.success(request, t("disclosures.saved"))
        except services.DisclosureError as exc:
            _error(request, exc)
        return redirect("disclosures:supplier_categories", group_id=group.id, period_id=period.id, topic=topic)
    return render(request, "disclosures/supplier_categories.html", {
        "group": group, "period": period, "section": section, "categories": section.supplier_categories.all(),
        "paragraphs": _paragraphs(reference.for_period(period), ["G1.18"]), **rights,
    })


def pollutant_list(request, group_id, period_id, topic="E2"):
    """E2 only: the group admin lists the material pollutants per medium, from IEPR Annex II or its own (step 30a)."""
    from . import pollutants as annex

    if topic != services.POLLUTION:
        raise Http404
    group, period, section = _section_or_404(request, group_id, period_id, topic=topic)
    rights = _rights(request.user, group, period, topic)
    if request.method == "POST":
        require(request.user, Do.EDIT_DISCLOSURE, group, period, topic=topic)
        try:
            if request.POST.get("delete"):
                pollutant = get_object_or_404(section.pollutants, pk=request.POST.get("delete"))
                services.delete_pollutant(request.user, section, pollutant)
            else:
                row = request.POST.get("annex_row", "")
                services.add_pollutant(request.user, section, request.POST.get("medium", ""),
                                       annex_row=int(row) if row.isdigit() else None, name=request.POST.get("name", ""))
            messages.success(request, t("disclosures.saved"))
        except services.DisclosureError as exc:
            _error(request, exc)
        return redirect("disclosures:pollutants", group_id=group.id, period_id=period.id, topic=topic)
    material = {st.code for st in services.topic_status(period, topic).sub_topics}
    ref = annex.load()
    media = [{"key": m, "material": annex.MEDIUM_SUB_TOPIC[m] in material, "annex": ref.for_medium(m),
              "listed": [p for p in section.pollutants.all() if p.medium == m]} for m in annex.MEDIA]
    return render(request, "disclosures/pollutants.html", {
        "group": group, "period": period, "section": section, "media": media, "annex_verified": ref.verified,
        "annex_file": ref.data["source_file"], "paragraphs": _paragraphs(reference.for_period(period), ["E2.15"]), **rights,
    })
