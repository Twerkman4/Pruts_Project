"""Layout context: the group in view, the left navigation and the workbench steps. Only links the user may open."""

from django.urls import reverse

from access.policy import Action, current_period, decide, entities_visible_to, groups_for, selectable_periods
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

        done["dma"] = MaterialityAssessment.objects.filter(period=period, status=AssessmentStatus.APPROVED).exists()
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
    path = request.path
    nav = [{"section": None, "links": [_link("home.title", reverse("core:home"), path)]}]
    context = {"layout_group": group, "layout_entity": entity, "layout_nav": nav}
    if group is None:
        return context
    context["layout_period"] = current_period(group)
    context["layout_periods"] = list(selectable_periods(group))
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
    if decide(user, Action.VIEW_DMA, group):
        links = {key: _link(label, url, path) for key, label, url in _menu_steps(group)}
        links["scope3"]["sub"] = True  # scope 3 amounts are part of the GHG emissions (E1-8)
        overview = _link("nav.esrs", reverse("esrs:overview", args=[group.id]), path)
        overview["active"] = path == overview["url"]
        esrs2 = _link("nav.disclosures.ESRS2", reverse("disclosures:overview", args=[group.id, "ESRS2"]), path)  # step 43
        accounts = _link("nav.accounts", reverse("facts:accounts", args=[group.id]), path)  # step 47
        # Step 52: what uses the outcome of the DMA is marked as locked until the DMA is approved. The pages
        # themselves explain why and the services refuse the change (server side); the menu only shows it.
        from esrs.services import dma_approved

        if context["layout_period"] is not None and not dma_approved(context["layout_period"]):
            for link in (links["e1"], links["request"], links["emissions"], links["scope3"], overview):
                link["locked"] = True
        nav.append({"section": "nav.section.esrs2", "links": [links["dma"], esrs2, overview, accounts, _topic_link(group, "ESRS2", path)]})
        nav.append({"section": "nav.section.e1",
                    "links": [links[k] for k in ("e1", "request", "emissions", "scope3")]
                    + [_link("nav.e1_other", reverse("esrs:answers", args=[group.id, "E1"]), path), _topic_link(group, "E1", path)]})
        # The other topics in ESRS order (SPEC 8). A material topic of E2 to E5 has its group disclosures first
        # (policies, actions, targets; step 22); every topic shows its datapoints and phase-ins (SPEC 5.6).
        from disclosures.structure import TOPICS
        from esrs.catalogue import load

        material = _material_topics(context["layout_period"])
        for topic in load().topics:
            if topic["code"] in ("ESRS2", "E1"):
                continue
            topic_links = [_topic_link(group, topic["code"], path)]
            if topic["code"] in material and topic["code"] in TOPICS:
                topic_links.insert(0, _link(f'nav.disclosures.{topic["code"]}', reverse("disclosures:overview", args=[group.id, topic["code"]]), path))
                if topic["code"] == "E2":  # pollution metrics of the group (E2-4, step 30a)
                    topic_links.insert(1, _link("nav.pollution", reverse("calculations:pollution_group", args=[group.id]), path))
                if topic["code"] == "E3":  # water metrics of the group (E3-4, step 23)
                    topic_links.insert(1, _link("nav.water", reverse("calculations:water_group", args=[group.id]), path))
                if topic["code"] == "E5":  # waste metrics of the group (E5-5, step 24)
                    topic_links.insert(1, _link("nav.waste", reverse("calculations:waste_group", args=[group.id]), path))
                    topic_links.insert(2, _link("nav.materials", reverse("calculations:materials_group", args=[group.id]), path))
                if topic["code"] == "S1":  # own workforce metrics of the group (S1-5 to S1-7, step 27)
                    topic_links.insert(1, _link("nav.workforce", reverse("calculations:workforce_group", args=[group.id]), path))
                if topic["code"] == "G1":  # business conduct metrics of the group (G1-4 to G1-6, step 28b)
                    topic_links.insert(1, _link("nav.conduct", reverse("calculations:conduct_group", args=[group.id]), path))
            nav.append({"section_text": f'{topic["standard"]} {topic["title"]}', "links": topic_links})
        nav.append({"section": "nav.section.approval", "links": [links["review"]]})
        context["layout_steps_factory"] = lambda: _group_bar(group, path)
    if entity is not None:  # on an entity's pages, the step bar shows where that entity stands
        context["layout_steps_factory"] = lambda: _entity_steps(entity, path)
    entities = list(entities_visible_to(user, group))
    has_group_role = bool(decide(user, Action.VIEW_GROUP, group))
    if has_group_role and not user.show_entities:  # group roles choose whether the menu lists the entities (SPEC 8)
        entities = [entity] if entity is not None else []
    if entities or has_group_role:
        links = []
        for e in entities:
            base = reverse("submissions:entity_detail", args=[e.id])
            links.append(_link_entity(e, base, path))
            if entity is not None and entity.id == e.id:
                grids = _grid_urls(e)
                links += [_link(f"nav.entity_grid.{t}", url, path, sub=True) for t, url in grids] or [
                    _link("nav.entity_grid", _grid_url(e), path, sub=True)]
                links += [
                    _link("nav.entity_scope3", reverse("scope3:entity", args=[e.id]), path, sub=True),
                    _link("nav.entity_emissions", reverse("calculations:entity", args=[e.id]), path, sub=True),
                    _link("nav.entity_review", reverse("review:entity", args=[e.id]), path, sub=True),
                ]
                if any(t == "E3" for t, _ in grids):
                    links.append(_link("nav.entity_water", reverse("calculations:water_entity", args=[e.id]), path, sub=True))
                if any(t == "E2" for t, _ in grids):
                    links.append(_link("nav.entity_pollution", reverse("calculations:pollution_entity", args=[e.id]), path, sub=True))
                if any(t == "E5" for t, _ in grids):
                    links.append(_link("nav.entity_waste", reverse("calculations:waste_entity", args=[e.id]), path, sub=True))
                    links.append(_link("nav.entity_materials", reverse("calculations:materials_entity", args=[e.id]), path, sub=True))
                if any(t == "S1" for t, _ in grids):
                    links.append(_link("nav.entity_workforce", reverse("calculations:workforce_entity", args=[e.id]), path, sub=True))
                if any(t == "G1" for t, _ in grids):
                    links.append(_link("nav.entity_conduct", reverse("calculations:conduct_entity", args=[e.id]), path, sub=True))
        nav.append({"section": "nav.section.entities", "links": links, "toggle": has_group_role, "showing": user.show_entities})
    if "layout_admin_url" in context:  # one link to the administration area (SPEC 8, step 40)
        nav.append({"section": "nav.section.admin", "links": [_link("nav.admin_area", context["layout_admin_url"], path)]})
    return context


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
