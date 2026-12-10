"""Layout context: the group in view, the left navigation and the workbench steps. Only links the user may open."""

from django.urls import reverse

from access.policy import Action, current_period, decide, entities_visible_to, groups_for
from tenancy.models import Entity, ReportingGroup


def _group_and_entity(request):
    user = request.user
    match = getattr(request, "resolver_match", None)
    kwargs = match.kwargs if match else {}
    groups = list(groups_for(user))
    group = entity = None
    if "group_id" in kwargs:
        group = next((g for g in groups if g.id == kwargs["group_id"]), None)
    elif "entity_id" in kwargs:
        entity = Entity.objects.filter(pk=kwargs["entity_id"]).select_related("group").first()
        if entity is not None:
            group = next((g for g in groups if g.id == entity.group_id), None)
            if group is None or entity not in entities_visible_to(user, group):
                group = entity = None
    if group is None and len(groups) == 1:
        group = groups[0]
    return group, entity


def _link(label_key, url, path, sub=False):
    return {"label": label_key, "url": url, "active": path == url or (url != "/" and path.startswith(url)), "sub": sub}


def _steps(group, path):
    """The reporting process as a step bar (SPEC section 5). Status is read only; nothing is decided here."""
    from disclosures.models import DisclosureSection, SectionStatus
    from materiality.models import AssessmentStatus, MaterialityAssessment
    from review.models import ApprovalStatus, PeriodApproval

    period = current_period(group)
    done = {}
    if period is not None:
        done["dma"] = MaterialityAssessment.objects.filter(period=period, status=AssessmentStatus.APPROVED).exists()
        from datarequests.models import DataRequest

        done["request"] = DataRequest.objects.filter(period=period).exists()
        done["emissions"] = period.calculation_runs.exists()
        done["review"] = PeriodApproval.objects.filter(period=period, status=ApprovalStatus.APPROVED).exists()
        done["e1"] = DisclosureSection.objects.filter(period=period, status=SectionStatus.APPROVED).exists()
    steps = [
        ("dma", "nav.dma", reverse("materiality:overview", args=[group.id])),
        ("request", "nav.data_request", reverse("datarequests:overview", args=[group.id])),
        ("scope3", "nav.scope3", reverse("scope3:overview", args=[group.id])),
        ("emissions", "nav.emissions", reverse("calculations:overview", args=[group.id])),
        ("review", "nav.review", reverse("review:group", args=[group.id])),
        ("e1", "nav.e1", reverse("disclosures:overview", args=[group.id])),
    ]
    return [
        {"key": key, "number": n, "label": label, "url": url, "done": done.get(key, False), "current": path.startswith(url)}
        for n, (key, label, url) in enumerate(steps, start=1)
    ]


def layout(request):
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated or not getattr(user, "tenant_id", None):
        return {}
    group, entity = _group_and_entity(request)
    path = request.path
    nav = [{"section": None, "links": [_link("home.title", reverse("core:home"), path)]}]
    context = {"layout_group": group, "layout_entity": entity, "layout_nav": nav}
    if group is None:
        return context
    context["layout_period"] = current_period(group)
    if decide(user, Action.VIEW_DMA, group):
        nav.append({"section": "nav.section.reporting", "links": [_link(s["label"], s["url"], path) for s in _steps(group, path)]})
        context["layout_steps_factory"] = lambda: _steps(group, path)
    entities = list(entities_visible_to(user, group))
    if entities:
        links = []
        for e in entities:
            base = reverse("submissions:entity_detail", args=[e.id])
            links.append(_link_entity(e, base, path))
            if entity is not None and entity.id == e.id:
                links += [
                    _link("nav.entity_scope3", reverse("scope3:entity", args=[e.id]), path, sub=True),
                    _link("nav.entity_emissions", reverse("calculations:entity", args=[e.id]), path, sub=True),
                    _link("nav.entity_review", reverse("review:entity", args=[e.id]), path, sub=True),
                ]
        nav.append({"section": "nav.section.entities", "links": links})
    admin_links = []
    if decide(user, Action.MANAGE_USERS, group):
        admin_links += [
            _link("nav.entities", reverse("tenancy:entity_list", args=[group.id]), path),
            _link("nav.users", reverse("tenancy:user_list", args=[group.id]), path),
            _link("nav.periods", reverse("tenancy:period_list", args=[group.id]), path),
        ]
    if decide(user, Action.VIEW_AUDIT_LOG, group):
        admin_links.append(_link("nav.audit_log", reverse("audit:audit_log", args=[group.id]), path))
    if admin_links:
        nav.append({"section": "nav.section.admin", "links": admin_links})
    return context


def _link_entity(entity, url, path):
    link = _link("", url, path)
    link["text"] = entity.name
    link["active"] = path == url
    return link
