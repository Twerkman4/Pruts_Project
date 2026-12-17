"""Layout context: the group in view, the left navigation and the workbench steps. Only links the user may open."""

from django.urls import reverse

from access.policy import Action, current_period, decide, entities_visible_to, groups_for, selectable_periods
from tenancy.models import ConsolidationUnit, Entity, ReportingGroup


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


def _unit_from_url(request, groups):
    """The sub-consolidation of a unit overview page (SPEC 8, step 83), if the user may see its group."""
    match = getattr(request, "resolver_match", None)
    if match is None or match.view_name != "core:unit_overview":
        return None
    unit = ConsolidationUnit.objects.filter(pk=match.kwargs.get("unit_id")).select_related("group").first()
    if unit is not None and any(g.id == unit.group_id for g in groups):
        return unit
    return None


def _node_in_view(request, user, group, entity, unit):
    """The node the menu follows (step 83): the entity or sub-consolidation of the page, else the choice of the user
    in the POV selector (a group or sub-consolidation), else the group. An entity chosen in the selector opens its own
    page, so on a group page the menu stays that of the group."""
    from core import workflow

    if entity is not None:
        return workflow.Node(workflow.ENTITY, entity, group)
    if unit is not None and unit.group_id == group.id:
        return workflow.Node(workflow.UNIT, unit, group)
    saved = request.session.get("pov", {}).get(str(group.id)) if hasattr(request, "session") else None
    node = workflow.node_from_key(group, saved) if saved else None
    if node is not None and node.kind != workflow.ENTITY:
        return node
    return workflow.Node(workflow.GROUP, group, group)


def _link(label_key, url, path, sub=False):
    return {"label": label_key, "url": url, "active": path == url or (url != "/" and path.startswith(url)), "sub": sub}


def _menu_steps(group):
    """The menu links of the reporting process (SPEC 8). The step bar is built by _group_bar (step 39)."""
    # Order of the simplified ESRS (2026/1563): ESRS 2 first, then the topic E1 in the order of its disclosure
    # requirements, then the approval of the whole report (SPEC 8).
    return [
        ("dma", "nav.dma", reverse("materiality:overview", args=[group.id])),
        ("e1", "nav.e1", reverse("disclosures:overview", args=[group.id, "E1"])),
        ("request", "nav.data_request", reverse("datarequests:overview", args=[group.id])),
        ("emissions", "nav.emissions", reverse("calculations:overview", args=[group.id])),
        ("scope3", "nav.scope3", reverse("scope3:overview", args=[group.id])),
        ("review", "nav.review", reverse("review:group", args=[group.id])),
    ]


def _group_bar(group, path):
    """The group step bar (SPEC 8, step 39): the four steps of the whole report, in process order. Status is read only.
    The data request step counts the active entities that submitted every theme."""
    from disclosures.models import DisclosureSection, SectionStatus
    from materiality.models import AssessmentStatus, MaterialityAssessment
    from review.models import ApprovalStatus, PeriodApproval
    from submissions.services import is_fully_submitted

    from core.texts import t

    period = current_period(group)
    done, status = {}, {}
    if period is not None:
        from datarequests.services import request_for

        done["dma"] = MaterialityAssessment.objects.filter(period=period, unit__isnull=True, entity__isnull=True, status=AssessmentStatus.APPROVED).exists()
        if request_for(period) is not None:
            active = list(group.entities.filter(is_active=True))
            submitted = sum(1 for e in active if is_fully_submitted(e, period))
            done["request"] = bool(active) and submitted == len(active)
            status["request"] = t("step.status.entities_submitted", done=submitted, total=len(active))
        sections = DisclosureSection.objects.filter(period=period)
        done["results"] = sections.exists() and not sections.exclude(status=SectionStatus.APPROVED).exists()
        done["review"] = PeriodApproval.objects.filter(period=period, status=ApprovalStatus.APPROVED).exists()
        from esrs.services import group_column

        column = group_column(period)
        done["phase_in"] = bool(column)
        status["phase_in"] = t(f"phase_in.short.{column}") if column else t("phase_in.short.none")
    # Step 52: the phase-in follows the DMA. The BP-2 page with the phase-in choice is its own step; group
    # disclosures, calculated metrics and scope 3 amounts belong to the results step.
    phase_in = reverse("esrs:overview", args=[group.id])
    results = reverse("disclosures:overview", args=[group.id, "ESRS2"])
    results_prefixes = [reverse("disclosures:overview", args=[group.id, "E1"]).removesuffix("topics/E1/"),
                        reverse("calculations:overview", args=[group.id]), reverse("scope3:overview", args=[group.id])]
    steps = [
        ("dma", "step.bar.dma", reverse("materiality:overview", args=[group.id]), None),
        ("phase_in", "step.bar.phase_in", phase_in, [phase_in]),
        ("request", "step.bar.request", reverse("datarequests:overview", args=[group.id]), None),
        ("results", "step.bar.results", results, results_prefixes),
        ("review", "step.bar.review", reverse("review:group", args=[group.id]), None),
    ]
    locked = period is not None and not done.get("dma", False)
    return [
        {"key": key, "number": n, "label": label, "url": url, "done": done.get(key, False), "status": status.get(key, ""),
         "locked": locked and key in ("phase_in", "request"),
         "current": path == url if key == "phase_in" else any(path.startswith(p) for p in (prefixes or [url]))}
        for n, (key, label, url, prefixes) in enumerate(steps, start=1)
    ]


def _entity_steps(entity, path):
    """Where one entity stands (SPEC 5.3, step 39): the profile, each theme in ESRS order (E1 includes the scope 3
    amounts) and the review. Each theme shows open, complete or submitted. Read only."""
    from datarequests.grid import PROFILE_TOPIC
    from datarequests.services import entity_status, request_for
    from review.models import ReviewStatus
    from review.services import review_status
    from scope3.models import Scope3Submission
    from submissions.services import progress

    from core.texts import t

    period = current_period(entity.group)
    request = request_for(period) if period is not None else None
    if request is None:
        return []
    scope3 = Scope3Submission.objects.filter(entity=entity, period=period).first()
    scope3_done = bool(scope3 and scope3.is_locked)
    scope3_url = reverse("scope3:entity", args=[entity.id])
    steps = []
    for p in progress(request, entity, period, entity_status(request, entity)):
        url = reverse("datarequests:topic", args=[entity.id, p.theme])
        current = path.startswith(url) or (p.theme == "E1" and path.startswith(scope3_url))
        if p.theme == PROFILE_TOPIC:
            done = p.complete
            status = t("entity.step.status.profile_complete") if done else t("entity.step.status.open", count=p.open)
        elif p.submitted and (p.theme != "E1" or scope3_done):
            done, status = True, t("entity.step.status.submitted")
        elif p.submitted:  # E1 answers submitted, scope 3 amounts not yet
            done, status = False, t("entity.step.status.scope3_open")
        else:
            done = False
            status = t("entity.step.status.complete") if p.complete else t("entity.step.status.open", count=p.open)
        steps.append({"key": p.theme, "label": f"grid.topic.{p.theme}", "url": url, "done": done, "status": status,
                      "current": current})
    review_url = reverse("review:entity", args=[entity.id])
    steps.append({"key": "reviewed", "label": "entity.step.reviewed", "url": review_url, "status": "",
                  "done": review_status(entity, period) == ReviewStatus.REVIEWED, "current": path.startswith(review_url)})
    for n, step in enumerate(steps, start=1):
        step["number"] = n
    return steps


def layout(request):
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated or not getattr(user, "tenant_id", None):
        return {}
    group, entity = _group_and_entity(request)
    unit = _unit_from_url(request, list(groups_for(user)))
    if group is None and unit is not None:
        group = unit.group
    path = request.path
    nav = [{"section": None, "links": [_link("home.title", reverse("core:home"), path)]}]
    context = {"layout_group": group, "layout_entity": entity, "layout_nav": nav}
    if group is None:
        return context
    context["layout_period"] = current_period(group)
    context["layout_periods"] = list(selectable_periods(group))
    context["layout_two_open"] = sum(1 for p in context["layout_periods"] if p.status == "open") > 1  # step 66
    from administration.structure import blocks_for, in_area, may_open

    if may_open(user, group):
        context["layout_admin_url"] = reverse("administration:home", args=[group.id])
        if in_area(group, path):  # the administration area has its own menu (SPEC 8, step 40)
            context["layout_in_admin"] = True
            home = _link("admin.title", context["layout_admin_url"], path)
            home["active"] = path == home["url"]
            nav.append({"section": None, "links": [home]})
            for block, links in blocks_for(user, group):
                nav.append({"section": f"admin.block.{block}", "links": [_link(link.label, link.url, path) for link in links]})
            return context
    from core import workflow

    node = _node_in_view(request, user, group, entity, unit)
    entities = list(entities_visible_to(user, group))
    has_group_role = bool(decide(user, Action.VIEW_GROUP, group))
    context["layout_node"] = node
    selected = node.key if has_group_role or node.kind == workflow.ENTITY else ""
    options = workflow.pov_options(group, entities, selected, has_group_role) if has_group_role or len(entities) > 1 else []
    context["layout_pov"] = options
    if has_group_role:
        context["layout_card"] = workflow.card_for(node)
    if decide(user, Action.VIEW_DMA, group):
        nav.clear()  # the start page is item 1.1 of the first phase
        if node.kind == workflow.GROUP:
            nav.extend(_stage_plan(group, context["layout_period"], path))
            nav.extend(_sub_holding_block(group, path))
            context["layout_steps_factory"] = lambda: _topic_bar(group, path)
        elif node.kind == workflow.UNIT:
            nav.extend(_unit_plan(node, path))
    if entity is not None:  # on an entity's pages, the step bar shows where that entity stands
        context["layout_steps_factory"] = lambda: []  # the sidebar is the only navigation of an entity (step 65)
    if has_group_role and node.kind == workflow.UNIT:
        entities = []  # the entities of the sub-consolidation are listed in its own block
    elif has_group_role and node.kind == workflow.ENTITY:
        entities = [entity]  # an entity in view: only that entity, the way up is in the card (step 83)
    elif has_group_role and not user.show_entities:  # group roles choose whether the menu lists the entities (SPEC 8)
        entities = []
    if entities or (has_group_role and node.kind == workflow.GROUP):
        links = []
        for e in entities:
            base = reverse("submissions:entity_detail", args=[e.id])
            links.append(_link_entity(e, base, path))
            if entity is not None and entity.id == e.id:
                links += _entity_stage_plan(e, path, user)
        nav.append({"section": "nav.section.entities", "links": links,
                    "toggle": has_group_role and node.kind == workflow.GROUP, "showing": user.show_entities})
    if "layout_admin_url" in context:  # one link to the administration area (SPEC 8, step 40)
        nav.append({"section": "nav.section.admin", "links": [_link("nav.admin_area", context["layout_admin_url"], path)]})
    return context


def _sub_holding_block(group, path):
    """At the group, one block with the sub-consolidations that are a DMA scope (SPEC 8, step 83). Empty when there are none."""
    from core import workflow

    links = [_link("", workflow.Node(workflow.UNIT, u, group).url, path, sub=True) | {"text": workflow.Node(workflow.UNIT, u, group).cons_label}
             for u in workflow.dma_scopes(group)]
    return [{"section": "nav.section.sub_holdings", "links": links}] if links else []


def _unit_plan(node, path):
    """The menu of a sub-consolidation in view (SPEC 8, step 83): its own page, for a DMA scope the DMA and the data
    request, and the entities under it. The DMA is the one of this sub-holding (step 85); the data request is still
    one request for the whole group, with own dates per sub-holding (step 87). The server keeps deciding who may open what."""
    from core import workflow

    unit, group = node.obj, node.group
    home = _link("workflow.unit_home", node.url, path)
    home["active"] = path == node.url
    blocks = [{"section": None, "links": [home]}]
    if node.level == workflow.LEVEL_DMA:
        blocks.append({"section": "nav.section.dma_scope", "links": [
            _link("nav.dma", reverse("materiality:overview_unit", args=[group.id, unit.id]), path),
            _link("nav.data_request", reverse("datarequests:overview", args=[group.id]), path)]})
    links = [_link_entity(e, reverse("submissions:entity_detail", args=[e.id]), path) for e in workflow.entities_under(node)]
    blocks.append({"section": "nav.section.entities", "links": links})
    return blocks


# Result pages of the entity per topic (the group menu has the same, _TOPIC_METRICS). Step 65.
_ENTITY_RESULTS = {
    "E2": [("nav.entity_pollution", "calculations:pollution_entity")],
    "E3": [("nav.entity_water", "calculations:water_entity")],
    "E5": [("nav.entity_waste", "calculations:waste_entity"), ("nav.entity_materials", "calculations:materials_entity")],
    "S1": [("nav.entity_workforce", "calculations:workforce_entity")],
    "G1": [("nav.entity_conduct", "calculations:conduct_entity")],
}


def _entity_stage_plan(entity, path, user=None):
    """The sidebar of one entity as a stage plan (SPEC 8, step 65): Overview, 1 Profile and sites, one numbered stage per
    theme in ESRS order (the input grid first, then scope 3 and the results of that theme), then Review and submit.
    Read only; every page keeps its own rights."""
    from datarequests.grid import PROFILE_TOPIC
    from datarequests.services import entity_status, request_for
    from submissions.services import progress

    period = current_period(entity.group)
    data_request = request_for(period) if period is not None else None
    links = [_link("nav.entity_overview", reverse("submissions:entity_detail", args=[entity.id]), path, sub=True)]
    links[0]["active"] = path == links[0]["url"]
    if entity.own_dma and user is not None and decide(user, Action.VIEW_DMA, entity):  # step 88: the DMA of this entity
        dma_url = reverse("materiality:overview_entity", args=[entity.group_id, entity.id])
        dma_link = _link("nav.entity_dma", dma_url, path, sub=True)
        dma_link["active"] = path.startswith(dma_url)
        links.append(dma_link)
    if data_request is not None:
        from core.texts import t

        themes = progress(data_request, entity, period, entity_status(data_request, entity))
        number = 0
        for p in themes:
            number += 1
            url = reverse("datarequests:topic", args=[entity.id, p.theme])
            if p.theme == PROFILE_TOPIC:
                link = _link("nav.entity_profile", url, path, sub=True)
                link["note"] = "" if p.complete else "nav.entity_start_here"
            else:
                link = _link(f"nav.entity_stage.{p.theme}", url, path, sub=True)
                link["note"] = ""
            link["active"] = path == url
            link["status"] = "" if p.complete else t("nav.entity_open", count=p.open)
            links.append(_coded(str(number), link, done=p.complete or p.submitted))
            if p.theme == "E1":
                for label, name in (("nav.entity_scope3", "scope3:entity"), ("nav.entity_emissions", "calculations:entity")):
                    child = _link(label, reverse(name, args=[entity.id]), path, sub=True)
                    child["indent"] = True
                    links.append(child)
            for label, name in _ENTITY_RESULTS.get(p.theme, []):
                child = _link(label, reverse(name, args=[entity.id]), path, sub=True)
                child["indent"] = True
                links.append(child)
        review = _coded(str(number + 1), _link("nav.entity_review", reverse("review:entity", args=[entity.id]), path, sub=True))
        links.append(review)
    return links


def _coded(code, link, done=False, locked=False):
    link.update(code=code, done=done, locked=locked)
    return link


def _stage_plan(group, period, path):
    """The sidebar of the group as four phases (SPEC 8, step 54). The menu only shows; the server decides who may do
    what. Phase 1 and the topics wait for the approved DMA (step 52): their links show a lock."""
    from disclosures.structure import TOPICS
    from esrs.catalogue import load
    from esrs.services import dma_approved, group_column

    approved = period is not None and dma_approved(period)
    waiting = period is not None and not approved
    steps = {key: _link(label, url, path) for key, label, url in _menu_steps(group)}
    scoping = _link("nav.scoping", reverse("esrs:overview", args=[group.id]), path)
    scoping["active"] = path == scoping["url"]
    accounts = _link("nav.accounts", reverse("facts:accounts", args=[group.id]), path)
    phase1 = [
        _coded("1.1", _link("home.title", reverse("core:home"), path)),
        _coded("1.2", steps["dma"], done=approved),
        _coded("1.3", scoping, done=bool(period is not None and group_column(period)), locked=waiting),
        _coded("1.4", steps["request"], locked=waiting),
        _coded("", accounts),
    ]
    phase2 = [_coded("2.1", _link("nav.disclosures.ESRS2", reverse("disclosures:overview", args=[group.id, "ESRS2"]), path))]
    material = _material_topics(period)
    topics, skipped = [], []
    for topic in load().topics:
        if topic["code"] == "ESRS2":
            continue
        code, text = topic["code"], f'{topic["standard"]} {topic["title"]}'
        if code == "E1":
            links = [steps["e1"], steps["emissions"], steps["scope3"],
                     _link("nav.e1_other", reverse("esrs:answers", args=[group.id, "E1"]), path)]
            steps["scope3"]["sub"] = True
            for link in links:
                link["locked"] = waiting
        elif code in material and code in TOPICS:
            links = [_link(f"nav.disclosures.{code}", reverse("disclosures:overview", args=[group.id, code]), path)]
            for key, name, view in _TOPIC_METRICS.get(code, []):
                links.append(_link(name, reverse(view, args=[group.id]), path))
        elif approved:
            skipped.append({"label": "", "text": text, "url": "", "active": False, "sub": False})
            continue
        else:
            links = [{"label": "nav.locked.dma", "url": "", "active": False, "sub": False, "locked": False}]
        topics.append({"code": code, "text": text, "links": links, "open": any(link["active"] for link in links)})
    if skipped:
        topics.append({"code": "", "label": "nav.skipped", "links": skipped, "open": False, "dim": True})
    review = _coded("4.1", steps["review"])
    return [
        {"phase": "nav.phase.1", "number": 1, "links": phase1},
        {"phase": "nav.phase.2", "number": 2, "links": phase2},
        {"phase": "nav.phase.3", "number": 3, "links": [], "groups": topics},
        {"phase": "nav.phase.4", "number": 4, "links": [review]},
    ]


# The extra group pages of a material topic (the metrics of the group), in order.
_TOPIC_METRICS = {
    "E2": [("pollution", "nav.pollution", "calculations:pollution_group")],
    "E3": [("water", "nav.water", "calculations:water_group")],
    "E5": [("waste", "nav.waste", "calculations:waste_group"), ("materials", "nav.materials", "calculations:materials_group")],
    "S1": [("workforce", "nav.workforce", "calculations:workforce_group")],
    "G1": [("conduct", "nav.conduct", "calculations:conduct_group")],
}


def _topic_bar(group, path):
    """The group step bar shows only inside a topic (step 54). Outside a topic the sidebar is the only navigation."""
    steps = _group_bar(group, path)
    return steps if any(s["key"] == "results" and s["current"] for s in steps) else []


def _topic_link(group, code, path):
    link = _link("nav.topic_datapoints", reverse("esrs:topic", args=[group.id, code]), path)
    link["active"] = path == link["url"]
    return link


def _material_topics(period):
    """The topics after E1 with group disclosures in the tool (E2 to E5, S1) that are material in the approved DMA of
    the period (only those appear; SPEC 5.6)."""
    if period is None:
        return set()
    from disclosures.services import topic_status
    from disclosures.structure import TOPICS

    return {t for t in TOPICS if t != "E1" and topic_status(period, t).material}


def _grid_urls(entity):
    """One input grid per topic with questions for the entity (step 22)."""
    from datarequests.grid import PROFILE_TOPIC, topics_for
    from datarequests.services import current_request

    request = current_request(entity.group)
    topics = [t for t in topics_for(request, entity) if t != PROFILE_TOPIC] if request else []
    return [(t, reverse("datarequests:topic", args=[entity.id, t])) for t in topics]


def _grid_url(entity):
    """The input grid of the first topic of the entity, or the entity page when there is no data request yet."""
    from datarequests.grid import PROFILE_TOPIC, topics_for
    from datarequests.services import current_request

    request = current_request(entity.group)
    topics = [t for t in topics_for(request, entity) if t != PROFILE_TOPIC] if request else []
    if topics:
        return reverse("datarequests:topic", args=[entity.id, topics[0]])
    return reverse("submissions:entity_detail", args=[entity.id])


def _link_entity(entity, url, path):
    link = _link("", url, path)
    link["text"] = entity.name
    link["active"] = path == url
    return link


def tour(request):
    """The spotlight tour (step 63): on a page opened with ?tour=<step>, the steps that /account/tour/ stored in the
    session. The steps hold only texts and URLs of the user's own pages."""
    number = request.GET.get("tour", "")
    user = getattr(request, "user", None)
    if not number.isdigit() or user is None or not user.is_authenticated:
        return {}
    from accounts.tour import SESSION_KEY

    steps = request.session.get(SESSION_KEY)
    if not steps:
        return {}
    return {"layout_tour": {"steps": steps, "current": min(max(int(number), 1), len(steps))}}
