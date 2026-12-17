"""The path through one topic (step 52, SPEC section 8): material? -> phase-in -> group disclosures -> entity data ->
metrics -> approved. Read only: every status comes from data that the tool already holds. Nothing is stored.

A step is "done", "open", "blocked" (an earlier step must be done first) or "not_needed" (for example entity data
for a topic without entity questions, or every step after "material" for a topic that is not material)."""

from dataclasses import dataclass, field

from django.urls import reverse

DONE, OPEN, BLOCKED, NOT_NEEDED = "done", "open", "blocked", "not_needed"
STEPS = ("material", "phase_in", "disclosures", "entity_data", "metrics", "approved")

# The metrics page of the group per topic (the menu links of SPEC 8).
METRICS_URLS = {
    "E1": "calculations:overview",
    "E2": "calculations:pollution_group",
    "E3": "calculations:water_group",
    "E5": "calculations:waste_group",
    "S1": "calculations:workforce_group",
    "G1": "calculations:conduct_group",
}


@dataclass
class Step:
    key: str
    number: int
    status: str
    detail: str = ""  # language key
    values: dict = field(default_factory=dict)  # values for the detail text
    url: str = ""

    @property
    def label(self):
        return f"flow.step.{self.key}"


@dataclass
class PeriodFacts:
    """What every topic of one period shares; read once for a page with many topics (the BP-2 matrix)."""

    dma_approved: bool
    column: str
    request: object
    entity_themes: dict  # entity id -> set of themes with questions
    submitted: dict  # entity id -> set of submitted themes
    has_run: bool


def period_facts(group, period) -> PeriodFacts:
    from calculations.models import CalculationRun
    from datarequests.services import request_for
    from esrs.services import group_column
    from materiality.models import AssessmentStatus, MaterialityAssessment
    from submissions.services import submitted_themes, themes

    dma_approved = MaterialityAssessment.objects.filter(period=period, unit__isnull=True, entity__isnull=True, status=AssessmentStatus.APPROVED).exists()
    request = request_for(period)
    entities = list(group.entities.filter(is_active=True)) if request is not None else []
    return PeriodFacts(
        dma_approved=dma_approved,
        column=group_column(period),
        request=request,
        entity_themes={e.id: set(themes(e, period)) for e in entities},
        submitted={e.id: submitted_themes(e, period) for e in entities},
        has_run=CalculationRun.objects.filter(group=group, period=period).exists(),
    )


def topic_flow(group, period, topic, facts: PeriodFacts | None = None) -> list[Step]:
    from disclosures.services import section_for, topic_status
    from disclosures.structure import GENERAL

    facts = facts or period_facts(group, period)
    steps = []

    def add(key, status, detail="", url="", **values):
        steps.append(Step(key=key, number=len(steps) + 1, status=status, detail=detail, values=values, url=url))

    dma_url = reverse("materiality:overview", args=[group.id])
    if not facts.dma_approved:
        add("material", OPEN, "flow.detail.dma_open", dma_url)
        for key in STEPS[1:]:
            add(key, BLOCKED, "flow.detail.after_dma")
        return steps
    material = topic == GENERAL or topic_status(period, topic).material
    if not material:
        add("material", NOT_NEEDED, "flow.detail.not_material", dma_url)
        for key in STEPS[1:]:
            add(key, NOT_NEEDED, "")
        return steps
    add("material", DONE, "flow.detail.always" if topic == GENERAL else "flow.detail.material", dma_url)

    add("phase_in", DONE if facts.column else OPEN,
        "flow.detail.column_chosen" if facts.column else "flow.detail.column_open", reverse("esrs:overview", args=[group.id]),
        column=_short_column(facts.column))

    section = section_for(period, topic)
    disclosures_url = f"{reverse('disclosures:overview', args=[group.id, topic])}?period={period.id}"
    if section is None:
        add("disclosures", OPEN, "flow.detail.not_started", disclosures_url)
    elif section.is_approved:
        add("disclosures", DONE, "flow.detail.approved", disclosures_url)
    else:
        add("disclosures", OPEN, "flow.detail.in_progress", disclosures_url)

    with_theme = [e for e, found in facts.entity_themes.items() if topic in found]
    request_url = reverse("datarequests:overview", args=[group.id])
    if facts.request is None:
        add("entity_data", OPEN, "flow.detail.request_open", request_url)
    elif not with_theme:
        add("entity_data", NOT_NEEDED, "flow.detail.no_entity_questions")
    else:
        done = sum(1 for e in with_theme if topic in facts.submitted.get(e, set()))
        add("entity_data", DONE if done == len(with_theme) else OPEN, "flow.detail.entities_submitted", request_url,
            done=done, total=len(with_theme))
    entity_status = steps[-1].status

    metrics = METRICS_URLS.get(topic)
    if metrics is None:
        add("metrics", NOT_NEEDED, "flow.detail.no_metrics")
    elif entity_status == NOT_NEEDED:
        add("metrics", DONE, "flow.detail.metrics_ready", reverse(metrics, args=[group.id]))
    elif entity_status != DONE:
        add("metrics", BLOCKED, "flow.detail.after_entity_data", reverse(metrics, args=[group.id]))
    elif topic == "E1" and not facts.has_run:
        add("metrics", OPEN, "flow.detail.run_open", reverse(metrics, args=[group.id]))
    else:
        add("metrics", DONE, "flow.detail.metrics_ready", reverse(metrics, args=[group.id]))

    if section is not None and section.is_approved:
        add("approved", DONE, "flow.detail.approved", f"{disclosures_url}#approval")
    else:
        add("approved", OPEN, "flow.detail.approve_open", f"{disclosures_url}#approval")
    return steps


def _short_column(column):
    from core.texts import t

    return t(f"phase_in.short.{column}") if column else ""


def topic_names():
    """(code, name) of every topic with a group disclosures section, in ESRS order (for the BP-2 matrix)."""
    from disclosures.structure import SECTION_TOPICS
    from esrs.catalogue import load

    names = {tp["code"]: f'{tp["standard"]} {tp["title"]}' for tp in load().topics}
    return [(code, names.get(code, code)) for code in SECTION_TOPICS]


def next_step(steps):
    """The first step that is open: the one to work on now."""
    return next((s for s in steps if s.status == OPEN), None)
