"""All changes to the group disclosures of a topic (E1 to E5) go through these functions. Each one checks access and writes the audit log.

Numbers are never made up here. The only calculation is the progress of a GHG target against the approved figures,
done with exact decimals.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.forms.models import model_to_dict
from django.utils import timezone

from access.policy import Action as Do
from access.policy import require
from audit.models import AuditAction
from audit.services import normalise, record
from materiality.models import IRO, AssessmentStatus, MaterialityAssessment, SubTopic

from . import reference, structure
from .models import (
    Action,
    ActionKind,
    DisclosureSection,
    MetricKind,
    NarrativeAnswer,
    Policy,
    RiskClassification,
    RiskType,
    SectionStatus,
    Target,
    TargetValue,
    ValueKind,
)

TOPIC = "E1"
WATER = "E3"
RUN_SOURCE = "approved_run:"
ONE_DECIMAL = Decimal("0.1")
TONNES = Decimal("0.001")
HUNDRED = Decimal("100")
SCOPE_KEYS = {1: "scope1", 3: "scope3"}


class DisclosureError(ValueError):
    """Raised with a language-file key."""


# Materiality ------------------------------------------------------------------------------------------------------


@dataclass
class TopicStatus:
    dma_approved: bool
    material: bool
    sub_topics: list
    iros: list

    @property
    def risks(self):
        return [i for i in self.iros if i.iro_type == "risk"]


E1Status = TopicStatus


def topic_status(period, topic=TOPIC) -> TopicStatus:
    """Is the topic material in the approved DMA of this period? Which of its sub-topics and IROs are there?"""
    from materiality.services import item_is_material

    assessment = MaterialityAssessment.objects.filter(period=period, unit__isnull=True, entity__isnull=True).first()
    if assessment is None or assessment.status != AssessmentStatus.APPROVED:
        return TopicStatus(False, False, [], [])
    if topic == structure.GENERAL:  # ESRS 2 always applies once the DMA is approved (SPEC 5.12)
        return TopicStatus(True, True, [], [])
    items = list(assessment.items.filter(sub_topic__topic__code=topic).select_related("sub_topic"))
    material_items = [i for i in items if item_is_material(i, assessment)]
    from materiality.services import iros_of

    iros = list(iros_of(material_items))  # step 86: for the derived top, the IROs of its parts
    return TopicStatus(True, bool(material_items), [i.sub_topic for i in material_items], iros)


def e1_status(period) -> TopicStatus:
    return topic_status(period, TOPIC)


def section_for(period, topic=TOPIC):
    return DisclosureSection.objects.filter(period=period, topic_code=topic).first()


def _editable(actor, section):
    require(actor, Do.EDIT_DISCLOSURE, section.group, section.period, topic=section.topic_code)
    status = topic_status(section.period, section.topic_code)
    if not status.dma_approved:
        raise DisclosureError("disclosures.error.dma_not_approved")
    if not status.material:
        raise DisclosureError("disclosures.error.not_material")
    return status


@transaction.atomic
def start_section(actor, group, period, topic=TOPIC):
    if topic not in structure.SECTION_TOPICS:
        raise DisclosureError("disclosures.error.invalid")
    require(actor, Do.EDIT_DISCLOSURE, group, period, topic=topic)
    existing = section_for(period, topic)
    if existing is not None:
        return existing
    status = topic_status(period, topic)
    if not status.dma_approved:
        raise DisclosureError("disclosures.error.dma_not_approved")
    if not status.material:
        raise DisclosureError("disclosures.error.not_material")
    try:
        ref = reference.for_period(period)
    except reference.NoReference as exc:
        raise DisclosureError("disclosures.error.no_reference") from exc
    section = DisclosureSection.objects.create(group=group, period=period, topic_code=topic, reference_sha256=ref.sha256)
    record(AuditAction.CREATE, actor=actor, obj=section, new={"period": period.name, "topic": topic, "reference_sha256": ref.sha256})
    return section


def _locked_section(section):
    return DisclosureSection.objects.select_for_update().get(pk=section.pk)


# Questions that decide which datapoints apply ----------------------------------------------------------------------


@transaction.atomic
def set_switch(actor, section, switch, value):
    _editable(actor, section)
    if switch not in structure.switches_for(section.topic_code) or value not in (True, False, None):
        raise DisclosureError("disclosures.error.invalid")
    section = _locked_section(section)
    old = getattr(section, switch)
    setattr(section, switch, value)
    section.save(update_fields=[switch])
    record(AuditAction.UPDATE, actor=actor, obj=section, old={switch: old}, new={switch: value})
    return section


def phase_in_for(datapoint, section):
    """The phase-in entries of a datapoint that apply to the group: the group's column of the period (step 29), else
    all columns while none is chosen."""
    from esrs.services import group_column

    phase_in = datapoint.get("phase_in", {})
    column = group_column(section.period)
    if column:
        return {k: v for k, v in phase_in.items() if k == column}
    return phase_in


@transaction.atomic
def set_no_items_reason(actor, section, kind, text):
    _editable(actor, section)
    field = {"policies": "no_policies_reason", "actions": "no_actions_reason", "targets": "no_targets_reason"}.get(kind)
    if field is None:
        raise DisclosureError("disclosures.error.invalid")
    section = _locked_section(section)
    old = getattr(section, field)
    setattr(section, field, (text or "").strip())
    section.save(update_fields=[field])
    record(AuditAction.UPDATE, actor=actor, obj=section, old={field: old}, new={field: getattr(section, field)})
    return section


# Narrative datapoints ---------------------------------------------------------------------------------------------


def _ask(datapoint_id, topic=TOPIC):
    for requirement in structure.narrative_for(topic).values():
        for ask in requirement.asks:
            if ask.datapoint_id == datapoint_id:
                return ask
    raise DisclosureError("disclosures.error.invalid")


def _answer_snapshot(answer):
    return {
        "text": answer.text,
        "amount": answer.amount,
        "year": answer.year,
        "not_applicable": answer.not_applicable,
        "not_applicable_reason": answer.not_applicable_reason,
    }


@transaction.atomic
def save_answer(actor, section, datapoint_id, part="", *, text="", amount=None, year=None, not_applicable=False, reason=""):
    """Store the group's answer. Empty input clears the answer. 'Not applicable' needs a reason."""
    _editable(actor, section)
    ask = _ask(datapoint_id, section.topic_code)
    if ask.kind == structure.CLASSIFICATION:
        raise DisclosureError("disclosures.error.invalid")
    if part not in structure.parts_of(ask, section):
        raise DisclosureError("disclosures.error.invalid")
    text, reason = (text or "").strip(), (reason or "").strip()
    if not_applicable:
        if not reason:
            raise DisclosureError("disclosures.error.reason_required")
        text, amount, year = "", None, None
    else:
        reason = ""
        kind = structure.part_kind(ask, part)
        if kind in (structure.AMOUNT, structure.COUNT, structure.PERCENT):
            text, year = "", None
            if amount is not None and amount < 0:
                raise DisclosureError("disclosures.error.negative")
            if kind == structure.PERCENT and amount is not None and amount > 100:
                raise DisclosureError("disclosures.error.percent")
            if kind == structure.COUNT and amount is not None and amount != amount.to_integral_value():
                raise DisclosureError("disclosures.error.whole_number")
        elif kind == structure.YEAR:
            text, amount = "", None
            if year is not None and not 1990 <= year <= 2100:
                raise DisclosureError("disclosures.error.year_range")
        elif kind == structure.YES_NO:
            amount, year = None, None
            if text not in ("", "yes", "no"):
                raise DisclosureError("disclosures.error.invalid")
        else:
            amount, year = None, None
    answer = NarrativeAnswer.objects.select_for_update().filter(section=section, datapoint_id=datapoint_id, part=part).first()
    old = _answer_snapshot(answer) if answer else None
    if answer is None:
        answer = NarrativeAnswer(section=section, datapoint_id=datapoint_id, part=part)
    answer.text, answer.amount, answer.year = text, amount, year
    answer.not_applicable, answer.not_applicable_reason = not_applicable, reason
    answer.updated_by = actor
    new = _answer_snapshot(answer)
    if old == new:
        return answer
    answer.save()
    record(AuditAction.UPDATE if old else AuditAction.CREATE, actor=actor, obj=answer, old=old, new=new)
    return answer


def answer_is_given(answer, ask):
    if answer is None:
        return False
    if answer.not_applicable:
        return True
    kind = structure.part_kind(ask, answer.part)
    if kind in (structure.AMOUNT, structure.COUNT, structure.PERCENT):
        return answer.amount is not None
    if kind == structure.YEAR:
        return answer.year is not None
    return bool(answer.text.strip())


@transaction.atomic
def classify_risk(actor, section, iro, risk_type):
    status = _editable(actor, section)
    if iro not in status.risks:
        raise DisclosureError("disclosures.error.not_an_e1_risk")
    existing = RiskClassification.objects.select_for_update().filter(section=section, iro=iro).first()
    if risk_type in ("", None):
        if existing:
            record(AuditAction.DELETE, actor=actor, obj=existing, old={"iro": iro.id, "risk_type": existing.risk_type})
            existing.delete()
        return None
    if risk_type not in RiskType.values:
        raise DisclosureError("disclosures.error.invalid")
    if existing and existing.risk_type == risk_type:
        return existing
    old = {"iro": iro.id, "risk_type": existing.risk_type} if existing else None
    item = existing or RiskClassification(section=section, iro=iro)
    item.risk_type = risk_type
    item.save()
    record(AuditAction.UPDATE if old else AuditAction.CREATE, actor=actor, obj=item, old=old, new={"iro": iro.id, "risk_type": risk_type})
    return item


# Policies, actions and targets ------------------------------------------------------------------------------------


def _snapshot(obj, links=()):
    data = model_to_dict(obj, exclude=["id", "section", *links])
    for name in links:
        data[name] = sorted(x.pk for x in getattr(obj, name).all()) if obj.pk else []
    return normalise(data)


def _check_links(section, status, links):
    allowed = {
        "iros": {i.pk for i in status.iros},
        "sub_topics": {s.pk for s in status.sub_topics},
        "policies": set(section.policies.values_list("pk", flat=True)),
        "actions": set(section.actions.values_list("pk", flat=True)),
    }
    for name, objs in links.items():
        if any(o.pk not in allowed[name] for o in objs):
            raise DisclosureError("disclosures.error.link_outside_section")


def _check_climate_fields(obj, topic):
    """Climate fields (mitigation or adaptation, decarbonisation lever, GHG reduction, GHG target) are E1 only."""
    if topic == TOPIC:
        if isinstance(obj, Action) and not obj.kind:
            raise DisclosureError("disclosures.error.invalid")
        return
    if isinstance(obj, Action) and (obj.kind or obj.decarbonisation_lever or obj.achieved_reduction_tco2e is not None
                                    or obj.expected_reduction_tco2e is not None):
        raise DisclosureError("disclosures.error.climate_fields_only_e1")
    if isinstance(obj, Target) and obj.is_ghg_target:
        raise DisclosureError("disclosures.error.climate_fields_only_e1")


def _check_rules(obj, topic=TOPIC):
    _check_climate_fields(obj, topic)
    if isinstance(obj, Action) and obj.related_to_water_stress and topic != WATER:
        raise DisclosureError("disclosures.error.water_stress_only_e3")
    if isinstance(obj, Action):
        if obj.kind == ActionKind.MITIGATION and not obj.decarbonisation_lever.strip():
            raise DisclosureError("disclosures.error.lever_required")
        if obj.kind == ActionKind.ADAPTATION and (obj.decarbonisation_lever or obj.achieved_reduction_tco2e is not None or obj.expected_reduction_tco2e is not None):
            raise DisclosureError("disclosures.error.lever_only_mitigation")
        low, high = obj.future_resources_min_eur, obj.future_resources_max_eur
        if (low is None) != (high is None):
            raise DisclosureError("disclosures.error.range_incomplete")
        if low is not None and low > high:
            raise DisclosureError("disclosures.error.range_order")
    if isinstance(obj, Target):
        _check_target(obj)


def _check_target(target):
    scopes = target.covered_scopes
    shares = {1: target.share_scope1, 2: target.share_scope2, 3: target.share_scope3}
    coverage = {1: target.coverage_scope1, 2: target.coverage_scope2, 3: target.coverage_scope3}
    if target.metric_kind == MetricKind.INTENSITY and not target.intensity_denominator.strip():
        raise DisclosureError("disclosures.error.denominator_required")
    if target.metric_kind == MetricKind.ABSOLUTE:
        target.intensity_denominator = ""
    if not target.unit.strip() and not (target.is_ghg_target and target.metric_kind == MetricKind.ABSOLUTE):
        raise DisclosureError("disclosures.error.unit_required")
    if not target.is_ghg_target:
        if scopes or target.scope2_method or any(v is not None for v in [*shares.values(), *coverage.values()]) or target.diverges_from_inventory:
            raise DisclosureError("disclosures.error.scopes_only_for_ghg")
        return
    if not scopes:
        raise DisclosureError("disclosures.error.scope_required")
    if target.covers_scope2 != bool(target.scope2_method):
        raise DisclosureError("disclosures.error.scope2_method")
    if any(shares[n] is not None for n in (1, 2, 3) if n not in scopes):
        raise DisclosureError("disclosures.error.share_for_uncovered_scope")
    if len(scopes) > 1:
        if any(shares[n] is None for n in scopes):
            raise DisclosureError("disclosures.error.shares_required")
        if sum(shares[n] for n in scopes) != HUNDRED:
            raise DisclosureError("disclosures.error.shares_total")
    if target.diverges_from_inventory:
        if any(coverage[n] is None for n in scopes) or not target.gases_covered.strip():
            raise DisclosureError("disclosures.error.coverage_required")
    if any(coverage[n] is not None for n in (1, 2, 3) if n not in scopes or not target.diverges_from_inventory):
        raise DisclosureError("disclosures.error.coverage_only_when_diverging")
    if target.metric_kind == MetricKind.ABSOLUTE:
        target.unit = "tCO2e"


LINKS = {Policy: ("iros", "sub_topics"), Action: ("policies", "iros"), Target: ("policies", "actions", "iros")}


@transaction.atomic
def save_item(actor, section, model, fields, links, instance=None):
    """Create or change a policy, action or target. `fields` are plain values, `links` are lists of objects."""
    status = _editable(actor, section)
    if instance is not None and instance.section_id != section.id:
        raise DisclosureError("disclosures.error.link_outside_section")
    _check_links(section, status, links)
    obj = instance if instance is not None else model(section=section)
    old = _snapshot(obj, LINKS[model]) if instance is not None else None
    for name, value in fields.items():
        setattr(obj, name, value.strip() if isinstance(value, str) else value)
    _check_rules(obj, section.topic_code)
    try:
        obj.full_clean(exclude=["section"])
    except ValidationError as exc:
        raise DisclosureError("disclosures.error.invalid") from exc
    obj.save()
    for name in LINKS[model]:
        getattr(obj, name).set(links.get(name, []))
    new = _snapshot(obj, LINKS[model])
    if old != new:
        record(AuditAction.UPDATE if old else AuditAction.CREATE, actor=actor, obj=obj, old=old, new=new)
    return obj


@transaction.atomic
def delete_item(actor, obj):
    _editable(actor, obj.section)
    model = type(obj)
    if isinstance(obj, Target):
        for value in obj.values.all():
            record(AuditAction.DELETE, actor=actor, obj=value, old=_value_snapshot(value))
            value.delete()
    record(AuditAction.DELETE, actor=actor, obj=obj, old=_snapshot(obj, LINKS[model]))
    for name in LINKS[model]:
        getattr(obj, name).clear()
    obj.delete()


def _value_snapshot(value):
    return {"target": value.target_id, "kind": value.kind, "year": value.year, "value": value.value, "source": value.source}


@transaction.atomic
def add_target_value(actor, target, kind, year, value, source="", *, from_run=False):
    _editable(actor, target.section)
    if kind not in ValueKind.values:
        raise DisclosureError("disclosures.error.invalid")
    if TargetValue.objects.filter(target=target, kind=kind, year=year).exists():
        raise DisclosureError("disclosures.error.value_exists")
    if kind == ValueKind.BASELINE and target.values.filter(kind=ValueKind.BASELINE).exists():
        raise DisclosureError("disclosures.error.one_baseline")
    source = (source or "").strip()
    if source.startswith(RUN_SOURCE) and not from_run:
        raise DisclosureError("disclosures.error.invalid")
    item = TargetValue(target=target, kind=kind, year=year, value=value, source=source)
    try:
        item.full_clean()
    except ValidationError as exc:
        raise DisclosureError("disclosures.error.invalid") from exc
    item.save()
    record(AuditAction.CREATE, actor=actor, obj=item, new=_value_snapshot(item))
    return item


@transaction.atomic
def baseline_from_approved_figures(actor, target):
    """Use the approved figures of this period as the baseline. The tool takes the value; nobody types it."""
    from review.services import live_approval

    period = target.section.period
    _editable(actor, target.section)
    if not target.is_ghg_target or target.metric_kind != MetricKind.ABSOLUTE:
        raise DisclosureError("disclosures.error.baseline_only_absolute_ghg")
    approval = live_approval(period)
    if approval is None:
        raise DisclosureError("disclosures.error.no_approved_figures")
    current = _approved_total(target, approval)
    return add_target_value(actor, target, ValueKind.BASELINE, period.end_date.year, current, f"{RUN_SOURCE}{approval.run_id}", from_run=True)


@transaction.atomic
def delete_target_value(actor, value):
    _editable(actor, value.target.section)
    record(AuditAction.DELETE, actor=actor, obj=value, old=_value_snapshot(value))
    value.delete()


# Progress of a GHG target (deterministic) -------------------------------------------------------------------------


@dataclass
class Progress:
    status: str  # a key suffix: ok, not_absolute_ghg, no_approved_figures
    current: Decimal | None = None
    run_id: int | None = None
    baseline: TargetValue | None = None
    goal: TargetValue | None = None
    reduction_pct: Decimal | None = None
    progress_pct: Decimal | None = None


def _approved_total(target, approval):
    """Sum of the approved group totals (tonnes CO2e) for the scopes the target covers, rounded half up to 0.001 t."""
    totals = approval.totals["group"]
    keys = [SCOPE_KEYS.get(n) or f"scope2_{target.scope2_method.split('_')[0]}" for n in target.covered_scopes]
    return sum((Decimal(totals[k]) for k in keys), Decimal("0")).quantize(TONNES, rounding=ROUND_HALF_UP)


def _pct(numerator, denominator):
    return (numerator / denominator * HUNDRED).quantize(ONE_DECIMAL, rounding=ROUND_HALF_UP)


def progress(target, period):
    """Current emissions in the target's scopes from the approved figures, and the progress against baseline and goal.

    reduction_pct = (baseline - current) / baseline x 100
    progress_pct  = (baseline - current) / (baseline - goal) x 100
    Both are rounded half up to one decimal. The goal is the target value with the latest year.
    """
    from review.services import live_approval

    if not target.is_ghg_target or target.metric_kind != MetricKind.ABSOLUTE:
        return Progress("not_absolute_ghg")
    approval = live_approval(period)
    if approval is None:
        return Progress("no_approved_figures")
    current = _approved_total(target, approval)
    values = list(target.values.all())
    baseline = next((v for v in values if v.kind == ValueKind.BASELINE), None)
    goals = sorted((v for v in values if v.kind == ValueKind.TARGET), key=lambda v: v.year)
    goal = goals[-1] if goals else None
    result = Progress("ok", current=current, run_id=approval.run_id, baseline=baseline, goal=goal)
    if baseline is not None and baseline.value != 0:
        result.reduction_pct = _pct(baseline.value - current, baseline.value)
        if goal is not None and goal.value != baseline.value:
            result.progress_pct = _pct(baseline.value - current, baseline.value - goal.value)
    return result


# Water stress per site (E3, step 23) ------------------------------------------------------------------------------


def water_stress_sites(section):
    """Every active site of the group with its mark, or None when the group admin has not marked it yet."""
    from datarequests.models import Site

    marks = {m.site_id: m for m in section.water_stress_sites.all()}
    sites = Site.objects.filter(entity__group=section.group, is_active=True).select_related("entity").order_by("entity__name", "name")
    return [(site, marks.get(site.id)) for site in sites]


@transaction.atomic
def set_water_stress(actor, section, site, in_area, basis):
    """Mark a site as in an area with water stress or not (E3 paragraphs 11, 13, 16(b)), with the basis (AR 2)."""
    from .models import WaterStressSite

    if section.topic_code != WATER:
        raise DisclosureError("disclosures.error.invalid")
    _editable(actor, section)
    if site.entity.group_id != section.group_id or in_area not in (True, False):
        raise DisclosureError("disclosures.error.invalid")
    basis = (basis or "").strip()
    if not basis:
        raise DisclosureError("disclosures.error.water_stress_basis_required")
    mark = WaterStressSite.objects.select_for_update().filter(section=section, site=site).first()
    old = {"in_area": mark.in_area, "basis": mark.basis} if mark else None
    if mark is None:
        mark = WaterStressSite(section=section, site=site)
    mark.in_area, mark.basis, mark.updated_by = in_area, basis, actor
    mark.save()
    new = {"site": site.name, "in_area": in_area, "basis": basis}
    if old != {"in_area": in_area, "basis": basis}:
        record(AuditAction.UPDATE if old else AuditAction.CREATE, actor=actor, obj=mark, old=old, new=new)
    return mark


def water_stress_site_ids(period):
    """Sites marked as in an area with water stress in the E3 section of the period."""
    from .models import WaterStressSite

    return set(WaterStressSite.objects.filter(section__period=period, section__topic_code=WATER, in_area=True)
               .values_list("site_id", flat=True))


# Pollutants (E2 paragraph 15, step 30a) -----------------------------------------------------------------------------

POLLUTION = "E2"


def add_pollutant(actor, section, medium, annex_row=None, name=""):
    """Add a material pollutant for one medium: a row of IEPR Annex II for that medium, or the group's own pollutant
    (AR 2) by name. Only the group admin, only in E2, only for a medium whose sub-topic is material. Logged."""
    from . import pollutants as annex
    from .models import Pollutant

    if section.topic_code != POLLUTION or medium not in annex.MEDIA:
        raise DisclosureError("disclosures.error.invalid")
    _editable(actor, section)
    if annex.MEDIUM_SUB_TOPIC[medium] not in {st.code for st in topic_status(section.period, POLLUTION).sub_topics}:
        raise DisclosureError("disclosures.error.pollutant_medium_not_material")
    cas = ""
    if annex_row is not None:
        row = annex.load().rows.get(annex_row)
        if row is None or medium not in row["media"]:
            raise DisclosureError("disclosures.error.pollutant_not_in_annex")
        name, cas = row["name"], row["cas"]
    name = (name or "").strip()
    if not name or len(name) > 200:
        raise DisclosureError("disclosures.error.pollutant_name")
    if Pollutant.objects.filter(section=section, medium=medium, name__iexact=name).exists():
        raise DisclosureError("disclosures.error.pollutant_exists")
    pollutant = Pollutant.objects.create(section=section, medium=medium, annex_row=annex_row, name=name, cas=cas, updated_by=actor)
    record(AuditAction.CREATE, actor=actor, obj=pollutant, new={"medium": medium, "annex_row": annex_row, "name": name, "cas": cas})
    return pollutant


def delete_pollutant(actor, section, pollutant):
    """Remove a pollutant. Not when an entity has already given an amount for it."""
    from datarequests.kinds import pollutant_part
    from datarequests.models import Answer

    if pollutant.section_id != section.id:
        raise DisclosureError("disclosures.error.invalid")
    _editable(actor, section)
    if Answer.objects.filter(requested_question__request__period_id=section.period_id, kind=pollutant_part(pollutant.id)).exists():
        raise DisclosureError("disclosures.error.pollutant_in_use")
    record(AuditAction.DELETE, actor=actor, obj=pollutant,
           old={"medium": pollutant.medium, "annex_row": pollutant.annex_row, "name": pollutant.name, "cas": pollutant.cas})
    pollutant.delete()


def pollutants(period):
    """The material pollutants of the E2 section of the period (UD2)."""
    from .models import Pollutant

    return list(Pollutant.objects.filter(section__period=period, section__topic_code=POLLUTION))


# Key materials (E5 paragraph 13, step 24b) --------------------------------------------------------------------------

CIRCULAR = "E5"


def _material_fields(name, description, raw_materials):
    name, description, raw_materials = (name or "").strip(), (description or "").strip(), (raw_materials or "").strip()
    if not name or not description:
        raise DisclosureError("disclosures.error.key_material_fields")
    if len(name) > 100:
        raise DisclosureError("disclosures.error.invalid")
    return {"name": name, "description": description, "raw_materials": raw_materials}


def _material_in_use(material):
    from datarequests.kinds import SEP, material_part
    from datarequests.models import Answer

    return Answer.objects.filter(requested_question__request__period_id=material.section.period_id,
                                 kind__startswith=material_part(material.id) + SEP).exists()


def save_key_material(actor, section, name, description, raw_materials, material=None):
    """Add a key material to the group's list, or change one. Only the group admin, only in E5, logged."""
    from .models import KeyMaterial

    if section.topic_code != CIRCULAR or (material is not None and material.section_id != section.id):
        raise DisclosureError("disclosures.error.invalid")
    _editable(actor, section)
    fields = _material_fields(name, description, raw_materials)
    if KeyMaterial.objects.filter(section=section, name__iexact=fields["name"]).exclude(pk=getattr(material, "pk", None)).exists():
        raise DisclosureError("disclosures.error.key_material_exists")
    if material is None:
        material = KeyMaterial.objects.create(section=section, updated_by=actor, **fields)
        record(AuditAction.CREATE, actor=actor, obj=material, new=fields)
        return material
    material = KeyMaterial.objects.select_for_update().get(pk=material.pk)
    old = {"name": material.name, "description": material.description, "raw_materials": material.raw_materials}
    if old != fields:
        for k, v in fields.items():
            setattr(material, k, v)
        material.updated_by = actor
        material.save()
        record(AuditAction.UPDATE, actor=actor, obj=material, old=old, new=fields)
    return material


# Regions outside the EEA (S1-7 paragraph 24 (c), step 27f) --------------------------------------------------------------

WORKFORCE = "S1"


def non_eea_countries(group):
    """The countries outside the EEA of the group's active entities, sorted. Each entity is one country."""
    from calculations import eea
    from tenancy.models import Entity

    countries = Entity.objects.filter(group=group, is_active=True).values_list("country", flat=True)
    return sorted({c for c in countries if not eea.is_eea(c)})


def country_regions(period):
    """country -> region chosen by the group admin in the S1 section of the period."""
    from .models import CountryRegion

    return dict(CountryRegion.objects.filter(section__period=period, section__topic_code=WORKFORCE).values_list("country", "region"))


def set_country_region(actor, section, country, region):
    """Give a country outside the EEA a region, or clear it with an empty region. Only in S1, only the group admin, logged."""
    from .models import CountryRegion

    if section.topic_code != WORKFORCE or country not in non_eea_countries(section.group):
        raise DisclosureError("disclosures.error.invalid")
    _editable(actor, section)
    region = " ".join((region or "").split())
    if len(region) > 100:
        raise DisclosureError("disclosures.error.invalid")
    row = CountryRegion.objects.select_for_update().filter(section=section, country=country).first()
    old = {"country": country, "region": row.region} if row else None
    if not region:
        if row is not None:
            row.delete()
            record(AuditAction.DELETE, actor=actor, obj=row, old=old)
        return None
    if row is None:
        row = CountryRegion.objects.create(section=section, country=country, region=region, updated_by=actor)
        record(AuditAction.CREATE, actor=actor, obj=row, new={"country": country, "region": region})
    elif row.region != region:
        row.region, row.updated_by = region, actor
        row.save()
        record(AuditAction.UPDATE, actor=actor, obj=row, old=old, new={"country": country, "region": region})
    return row


def delete_key_material(actor, section, material):
    """Remove a key material. Not when an entity has already given a weight for it: those answers would lose their row."""
    if material.section_id != section.id:
        raise DisclosureError("disclosures.error.invalid")
    _editable(actor, section)
    if _material_in_use(material):
        raise DisclosureError("disclosures.error.key_material_in_use")
    old = {"name": material.name, "description": material.description, "raw_materials": material.raw_materials}
    record(AuditAction.DELETE, actor=actor, obj=material, old=old)
    material.delete()


PRODUCT_TEXTS = ("durability", "repairability")
PRODUCT_WEIGHTS = ("product_weight", "product_recyclable_weight", "packaging_weight", "packaging_recyclable_weight")


def _product_fields(name, texts, weights):
    """Check a key product: a name, both texts, a product weight above 0 with its recyclable part, and the packaging
    weights both or neither. A recyclable part can never be above its weight. Weights are exact decimals (kg)."""
    from core import numbers

    name = (name or "").strip()
    fields = {"name": name, **{k: (texts.get(k) or "").strip() for k in PRODUCT_TEXTS}}
    if not name or not all(fields[k] for k in PRODUCT_TEXTS):
        raise DisclosureError("disclosures.error.key_product_fields")
    if len(name) > 100:
        raise DisclosureError("disclosures.error.invalid")
    for k in PRODUCT_WEIGHTS:
        raw = weights.get(k)
        if isinstance(raw, Decimal) or raw is None:
            value = raw
        else:
            raw = str(raw).strip()
            try:
                value = numbers.parse(raw) if raw else None
            except numbers.NumberFormatError:
                value = None
            if raw and value is None:
                raise DisclosureError("disclosures.error.key_product_weight")
        if value is not None and value < 0:
            raise DisclosureError("disclosures.error.key_product_weight")
        fields[k] = value
    if fields["product_weight"] is None or fields["product_weight"] == 0 or fields["product_recyclable_weight"] is None:
        raise DisclosureError("disclosures.error.key_product_weight")
    if (fields["packaging_weight"] is None) != (fields["packaging_recyclable_weight"] is None) or fields["packaging_weight"] == 0:
        raise DisclosureError("disclosures.error.key_product_packaging")
    if fields["product_recyclable_weight"] > fields["product_weight"] or (
            fields["packaging_weight"] is not None and fields["packaging_recyclable_weight"] > fields["packaging_weight"]):
        raise DisclosureError("disclosures.error.key_product_recyclable_above_weight")
    return fields


def _product_snapshot(fields):
    return {k: (str(v) if isinstance(v, Decimal) else v) for k, v in fields.items()}


def save_key_product(actor, section, name, texts, weights, product=None):
    """Add a key product to the group's list, or change one. Only the group admin, only in E5, logged."""
    from .models import KeyProduct

    if section.topic_code != CIRCULAR or (product is not None and product.section_id != section.id):
        raise DisclosureError("disclosures.error.invalid")
    _editable(actor, section)
    fields = _product_fields(name, texts, weights)
    if KeyProduct.objects.filter(section=section, name__iexact=fields["name"]).exclude(pk=getattr(product, "pk", None)).exists():
        raise DisclosureError("disclosures.error.key_product_exists")
    if product is None:
        product = KeyProduct.objects.create(section=section, updated_by=actor, **fields)
        record(AuditAction.CREATE, actor=actor, obj=product, new=_product_snapshot(fields))
        return product
    product = KeyProduct.objects.select_for_update().get(pk=product.pk)
    old = _product_snapshot({k: getattr(product, k) for k in fields})
    if old != _product_snapshot(fields):
        for k, v in fields.items():
            setattr(product, k, v)
        product.updated_by = actor
        product.save()
        record(AuditAction.UPDATE, actor=actor, obj=product, old=old, new=_product_snapshot(fields))
    return product


def delete_key_product(actor, section, product):
    if product.section_id != section.id:
        raise DisclosureError("disclosures.error.invalid")
    _editable(actor, section)
    record(AuditAction.DELETE, actor=actor, obj=product, old=_product_snapshot({k: getattr(product, k) for k in ("name", *PRODUCT_TEXTS, *PRODUCT_WEIGHTS)}))
    product.delete()


def key_products(period):
    """The key products of the E5 section of the period (UD6)."""
    from .models import KeyProduct

    return list(KeyProduct.objects.filter(section__period=period, section__topic_code=CIRCULAR))


# Biodiversity locations and metrics (E4 paragraphs 19 and 20, step 31) --------------------------------------------

BIODIVERSITY = "E4"
OWN_OPERATIONS = "own_operations"


def _biodiversity_section(actor, section, item=None):
    if section.topic_code != BIODIVERSITY or (item is not None and item.section_id != section.id):
        raise DisclosureError("disclosures.error.invalid")
    return _editable(actor, section)


def _location_snapshot(location):
    return {"site": location.site_id, "iro": location.iro_id, "sensitive_area": location.sensitive_area,
            "area_type": location.area_type, "activity": location.activity}


def biodiversity_iros(status):
    """The material E4 IROs in the own operations: only these can have a location (E4 paragraph 19 (a))."""
    return [i for i in status.iros if i.value_chain_location == OWN_OPERATIONS]


@transaction.atomic
def save_biodiversity_location(actor, section, site, iro, sensitive_area="", area_type="", activity="", location=None):
    """Link a site of the group to a material E4 IRO in the own operations, with the biodiversity-sensitive area and
    the activity when there is one. Only the group admin, only in E4, logged. A sensitive area needs its type and the
    activity (paragraph 19 (b) and (c))."""
    from datarequests.models import Site

    from .models import BiodiversityLocation

    status = _biodiversity_section(actor, section, location)
    if not Site.objects.filter(pk=getattr(site, "pk", None), entity__group=section.group, is_active=True).exists():
        raise DisclosureError("disclosures.error.biodiversity_site")
    if iro not in biodiversity_iros(status):
        raise DisclosureError("disclosures.error.biodiversity_iro")
    area, area_type, activity = (sensitive_area or "").strip(), (area_type or "").strip(), (activity or "").strip()
    if len(area) > 200 or len(area_type) > 200 or len(activity) > 5000:
        raise DisclosureError("disclosures.error.invalid")
    if area and (not area_type or not activity):
        raise DisclosureError("disclosures.error.biodiversity_area_fields")
    if not area and (area_type or activity):
        raise DisclosureError("disclosures.error.biodiversity_area_fields")
    duplicate = BiodiversityLocation.objects.filter(section=section, site=site, iro=iro).exclude(pk=getattr(location, "pk", None))
    if duplicate.exists():
        raise DisclosureError("disclosures.error.biodiversity_location_exists")
    if location is None:
        location = BiodiversityLocation.objects.create(section=section, site=site, iro=iro, sensitive_area=area,
                                                       area_type=area_type, activity=activity, updated_by=actor)
        record(AuditAction.CREATE, actor=actor, obj=location, new=_location_snapshot(location))
        return location
    location = BiodiversityLocation.objects.select_for_update().get(pk=location.pk)
    old = _location_snapshot(location)
    location.site, location.iro, location.sensitive_area, location.area_type, location.activity = site, iro, area, area_type, activity
    if old != _location_snapshot(location):
        location.updated_by = actor
        location.save()
        record(AuditAction.UPDATE, actor=actor, obj=location, old=old, new=_location_snapshot(location))
    return location


def delete_biodiversity_location(actor, section, location):
    _biodiversity_section(actor, section, location)
    record(AuditAction.DELETE, actor=actor, obj=location, old=_location_snapshot(location))
    location.delete()


def _metric_snapshot(metric):
    return {"name": metric.name, "unit": metric.unit, "value": str(metric.value), "method": metric.method}


@transaction.atomic
def save_biodiversity_metric(actor, section, name, unit, value, method, metric=None):
    """Add or change one of the group's metrics for its material impacts on biodiversity (E4 paragraph 20): name, unit,
    value and method. Only the group admin, only in E4, logged. The value is the group's own; the tool does not
    calculate it."""
    from core import numbers

    from .models import BiodiversityMetric

    _biodiversity_section(actor, section, metric)
    name, unit, method = (name or "").strip(), (unit or "").strip(), (method or "").strip()
    if not name or not unit or not method or len(name) > 200 or len(unit) > 40:
        raise DisclosureError("disclosures.error.biodiversity_metric_fields")
    if not isinstance(value, Decimal):
        raw = str(value or "").strip()
        try:
            value = numbers.parse(raw) if raw else None
        except numbers.NumberFormatError:
            value = None
    if value is None:
        raise DisclosureError("disclosures.error.biodiversity_metric_value")
    if BiodiversityMetric.objects.filter(section=section, name__iexact=name).exclude(pk=getattr(metric, "pk", None)).exists():
        raise DisclosureError("disclosures.error.biodiversity_metric_exists")
    if metric is None:
        metric = BiodiversityMetric.objects.create(section=section, name=name, unit=unit, value=value, method=method, updated_by=actor)
        record(AuditAction.CREATE, actor=actor, obj=metric, new=_metric_snapshot(metric))
        return metric
    metric = BiodiversityMetric.objects.select_for_update().get(pk=metric.pk)
    old = _metric_snapshot(metric)
    metric.name, metric.unit, metric.value, metric.method = name, unit, value, method
    if old != _metric_snapshot(metric):
        metric.updated_by = actor
        metric.save()
        record(AuditAction.UPDATE, actor=actor, obj=metric, old=old, new=_metric_snapshot(metric))
    return metric


def delete_biodiversity_metric(actor, section, metric):
    _biodiversity_section(actor, section, metric)
    record(AuditAction.DELETE, actor=actor, obj=metric, old=_metric_snapshot(metric))
    metric.delete()


def biodiversity(period):
    """(locations, metrics) of the E4 section of the period."""
    from .models import BiodiversityLocation, BiodiversityMetric

    locations = list(BiodiversityLocation.objects.filter(section__period=period, section__topic_code=BIODIVERSITY)
                     .select_related("site__entity", "iro__item__sub_topic", "updated_by"))
    metrics = list(BiodiversityMetric.objects.filter(section__period=period, section__topic_code=BIODIVERSITY).select_related("updated_by"))
    return locations, metrics


# Supplier categories (G1 paragraph 18 (a), step 28a) ----------------------------------------------------------------

BUSINESS_CONDUCT = "G1"
MAX_PAYMENT_DAYS = 365


def _days(raw, required):
    """Whole days from 0 to 365, in the user's input. Empty is None (only allowed when not required)."""
    if raw is None or str(raw).strip() == "":
        if required:
            raise DisclosureError("disclosures.error.supplier_category_days")
        return None
    text = str(raw).strip()
    if not text.isdigit():
        raise DisclosureError("disclosures.error.supplier_category_days")
    value = int(text)
    if value > MAX_PAYMENT_DAYS:
        raise DisclosureError("disclosures.error.supplier_category_days")
    return value


def _supplier_category_snapshot(category):
    return {"name": category.name, "standard_days": category.standard_days, "sme_days": category.sme_days}


@transaction.atomic
def save_supplier_category(actor, section, name, standard_days, sme_days="", category=None):
    """Add a supplier category with its standard payment terms, or change one. Only the group admin, only in G1,
    logged. The SME terms are given only when they are different from the standard terms."""
    from .models import SupplierCategory

    if section.topic_code != BUSINESS_CONDUCT or (category is not None and category.section_id != section.id):
        raise DisclosureError("disclosures.error.invalid")
    _editable(actor, section)
    name = (name or "").strip()
    if not name:
        raise DisclosureError("disclosures.error.supplier_category_name")
    if len(name) > 100:
        raise DisclosureError("disclosures.error.invalid")
    fields = {"name": name, "standard_days": _days(standard_days, True), "sme_days": _days(sme_days, False)}
    if SupplierCategory.objects.filter(section=section, name__iexact=name).exclude(pk=getattr(category, "pk", None)).exists():
        raise DisclosureError("disclosures.error.supplier_category_exists")
    if category is None:
        category = SupplierCategory.objects.create(section=section, updated_by=actor, **fields)
        record(AuditAction.CREATE, actor=actor, obj=category, new=fields)
        return category
    category = SupplierCategory.objects.select_for_update().get(pk=category.pk)
    old = _supplier_category_snapshot(category)
    if old != fields:
        for k, v in fields.items():
            setattr(category, k, v)
        category.updated_by = actor
        category.save()
        record(AuditAction.UPDATE, actor=actor, obj=category, old=old, new=fields)
    return category


@transaction.atomic
def delete_supplier_category(actor, section, category):
    if category.section_id != section.id:
        raise DisclosureError("disclosures.error.invalid")
    _editable(actor, section)
    record(AuditAction.DELETE, actor=actor, obj=category, old=_supplier_category_snapshot(category))
    category.delete()


def supplier_categories(period):
    """The supplier categories of the G1 section of the period (UD8)."""
    from .models import SupplierCategory

    return list(SupplierCategory.objects.filter(section__period=period, section__topic_code=BUSINESS_CONDUCT).select_related("updated_by"))


def key_materials(period):
    """The key materials of the E5 section of the period (UD6)."""
    from .models import KeyMaterial

    return list(KeyMaterial.objects.filter(section__period=period, section__topic_code=CIRCULAR))


# Completeness, approval and reopening -----------------------------------------------------------------------------


def problems(section):
    """What is still missing before the group admin can approve. A list of (language key, label)."""
    out = []
    section = DisclosureSection.objects.get(pk=section.pk)
    topic = section.topic_code
    status = topic_status(section.period, topic)
    if not status.dma_approved:
        out.append(("disclosures.problem.dma_not_approved", ""))
    elif not status.material:
        out.append(("disclosures.problem.not_material", ""))
    answers = {(a.datapoint_id, a.part): a for a in section.answers.all()}
    classified = set(section.risk_classifications.values_list("iro_id", flat=True))
    from esrs.services import omitted_ids

    omitted = omitted_ids(section.period)  # left out by the group admin because of a phase-in (SPEC 5.6)
    for requirement in structure.narrative_for(topic).values():
        for switch in requirement.switches:
            if structure.switch_applies(switch, section) and getattr(section, switch) is None:
                out.append(("disclosures.problem.question_open", f"disclosures.switch.{switch}"))
        for ask in requirement.asks:
            if not structure.applies(ask, section) or ask.optional or ask.datapoint_id in omitted:
                continue
            if any(getattr(section, s) is None for s, _ in ask.when):
                continue
            if ask.kind == structure.CLASSIFICATION:
                if any(r.pk not in classified for r in status.risks):
                    out.append(("disclosures.problem.risks_unclassified", ask.datapoint_id))
                continue
            for part in structure.parts_of(ask, section):
                if not answer_is_given(answers.get((ask.datapoint_id, part)), ask):
                    out.append(("disclosures.problem.datapoint_open", ask.datapoint_id + (f" ({part})" if part else "")))
    from esrs.services import group_problems

    if topic == TOPIC:
        for label in group_problems(section.period, "E1"):  # E1-8 to E1-11 on the page "Other E1 disclosures" (SPEC 5.6)
            out.append(("disclosures.problem.group_answer_open", label))
    from esrs.services import mismatched_omissions

    for datapoint_id in mismatched_omissions(section.period, topic):  # left out outside the group's column (step 29)
        out.append(("disclosures.problem.phase_in_not_in_column", datapoint_id))
    for kind, queryset, reason in [] if topic == structure.GENERAL else [  # ESRS 2: no policies, actions or targets
        ("policies", section.policies.all(), section.no_policies_reason),
        ("actions", section.actions.all(), section.no_actions_reason),
        ("targets", section.targets.all(), section.no_targets_reason),
    ]:
        if f"ESRS26_{topic}.{structure.GDR[kind]}" in omitted:
            continue  # left out because of a phase-in (S2 to S4: ESRS 1 paragraph 127 (a), step 27c)
        if not queryset.exists() and not reason.strip():
            out.append((f"disclosures.problem.no_{kind}", ""))
    if topic == WATER:
        for site, mark in water_stress_sites(section):
            if mark is None:
                out.append(("disclosures.problem.water_stress_unmarked", f"{site.entity.name} · {site.name}"))
    if topic == POLLUTION:
        from . import pollutants as annex

        listed = set(section.pollutants.values_list("medium", flat=True))
        for medium, code in annex.MEDIUM_SUB_TOPIC.items():
            if any(st.code == code for st in status.sub_topics) and medium not in listed:
                out.append(("disclosures.problem.no_pollutants", f"disclosures.pollutants.medium.{medium}"))
    if topic == WORKFORCE and any(st.code == "S1.2" for st in status.sub_topics):
        regions = country_regions(section.period)  # S1-7 paragraph 24 (c): every country outside the EEA needs a region
        for country in non_eea_countries(section.group):
            if country not in regions:
                out.append(("disclosures.problem.region_missing", country))
    if topic == CIRCULAR and any(st.code == "E5.1" for st in status.sub_topics) and not section.key_materials.exists():
        out.append(("disclosures.problem.no_key_materials", ""))  # resource inflows are material (E5 paragraph 13)
    if topic == CIRCULAR and any(st.code == "E5.2" for st in status.sub_topics) and not section.key_products.exists():
        out.append(("disclosures.problem.no_key_products", ""))  # resource outflows are material (E5 paragraph 15)
    if (topic == BIODIVERSITY and biodiversity_iros(status) and "ESRS26_E4-5_01" not in omitted
            and not section.biodiversity_locations.exists()):
        out.append(("disclosures.problem.no_biodiversity_locations", ""))  # E4 paragraph 19 (a)
    if topic == BUSINESS_CONDUCT and any(st.code == "G1.3" for st in status.sub_topics) and not section.supplier_categories.exists():
        out.append(("disclosures.problem.no_supplier_categories", ""))  # payment practices are material (G1 paragraph 18)
    for policy in section.policies.all():
        if not policy.iros.exists() and not policy.sub_topics.exists():
            out.append(("disclosures.problem.policy_unlinked", policy.name))
    for target in section.targets.prefetch_related("values"):
        kinds = {v.kind for v in target.values.all()}
        if ValueKind.TARGET not in kinds:
            out.append(("disclosures.problem.target_value_missing", target.name))
        if target.is_ghg_target and not all(x.strip() for x in [target.statement_1_5, target.framework_and_pathway, target.future_developments]):
            out.append(("disclosures.problem.ghg_statements_missing", target.name))
    return out


def _omitted(period):
    from esrs.services import omitted_ids

    return omitted_ids(period)


def _column(period):
    from esrs.services import group_column

    return group_column(period)


def _group_content(period):
    from esrs.services import group_content

    return group_content(period, "E1")


def content(section):
    """The full content of the section, as stored at approval."""
    topic = section.topic_code
    extra = {"other_e1_answers": _group_content(section.period)} if topic == TOPIC else {}
    if topic == structure.GENERAL:
        from .esrs2 import derived

        extra["derived"] = [{"datapoint_id": d.datapoint_id, "value": d.value} for d in derived(section.period)]
    if topic == WORKFORCE:
        extra["country_regions"] = dict(sorted(country_regions(section.period).items()))  # S1-7 (c), step 27f
    return normalise(
        {
            "topic": topic,
            "reference_sha256": section.reference_sha256,
            "switches": {s: getattr(section, s) for s in structure.switches_for(topic)},
            "phase_in_category": _column(section.period),
            "omitted_by_phase_in": sorted(_omitted(section.period)),
            **extra,
            "no_items_reasons": {
                "policies": section.no_policies_reason,
                "actions": section.no_actions_reason,
                "targets": section.no_targets_reason,
            },
            "answers": [
                {"datapoint_id": a.datapoint_id, "part": a.part, **_answer_snapshot(a)}
                for a in section.answers.order_by("datapoint_id", "part")
            ],
            "risk_classifications": [{"iro": c.iro_id, "risk_type": c.risk_type} for c in section.risk_classifications.order_by("iro_id")],
            "water_stress_sites": [{"site": m.site_id, "in_area": m.in_area, "basis": m.basis}
                                   for m in section.water_stress_sites.order_by("site_id")],
            "pollutants": [{"id": p.id, "medium": p.medium, "annex_row": p.annex_row, "name": p.name, "cas": p.cas}
                           for p in section.pollutants.order_by("id")],
            "key_materials": [{"id": m.id, "name": m.name, "description": m.description, "raw_materials": m.raw_materials}
                              for m in section.key_materials.order_by("id")],
            "key_products": [{"id": k.id, **_product_snapshot({f: getattr(k, f) for f in ("name", *PRODUCT_TEXTS, *PRODUCT_WEIGHTS)})}
                             for k in section.key_products.order_by("id")],
            "supplier_categories": [{"id": c.id, **_supplier_category_snapshot(c)} for c in section.supplier_categories.order_by("id")],
            "biodiversity_locations": [{"id": b.id, **_location_snapshot(b)} for b in section.biodiversity_locations.order_by("id")],
            "biodiversity_metrics": [{"id": m.id, **_metric_snapshot(m)} for m in section.biodiversity_metrics.order_by("id")],
            "policies": [{"id": p.pk, **_snapshot(p, LINKS[Policy])} for p in section.policies.all()],
            "actions": [{"id": a.pk, **_snapshot(a, LINKS[Action])} for a in section.actions.all()],
            "targets": [
                {"id": t.pk, **_snapshot(t, LINKS[Target]), "values": [_value_snapshot(v) for v in t.values.all()]}
                for t in section.targets.all()
            ],
        }
    )


@transaction.atomic
def approve(actor, section):
    require(actor, Do.APPROVE_DISCLOSURE, section.group, section.period, topic=section.topic_code)
    section = _locked_section(section)
    if problems(section):
        raise DisclosureError("disclosures.error.incomplete")
    if reference.for_period(section.period).sha256 != section.reference_sha256:
        raise DisclosureError("disclosures.error.reference_changed")
    record_ = content(section)
    section.status = SectionStatus.APPROVED
    section.approved_by, section.approved_at, section.approval_record = actor, timezone.now(), record_
    section.save(update_fields=["status", "approved_by", "approved_at", "approval_record"])
    record(AuditAction.APPROVE, actor=actor, obj=section, old={"status": "draft"}, new={"status": "approved", "content": record_})
    return section


@transaction.atomic
def reopen(actor, section, reason):
    reason = (reason or "").strip()
    if not reason:
        raise DisclosureError("submission.error.reason_required")
    require(actor, Do.REOPEN_DISCLOSURE, section.group, section.period, topic=section.topic_code)
    section = _locked_section(section)
    section.status = SectionStatus.DRAFT
    section.reopened_by, section.reopened_at, section.reopen_reason = actor, timezone.now(), reason
    section.save(update_fields=["status", "reopened_by", "reopened_at", "reopen_reason"])
    record(AuditAction.REOPEN, actor=actor, obj=section, old={"status": "approved"}, new={"status": "draft"}, reason=reason)
    return section
