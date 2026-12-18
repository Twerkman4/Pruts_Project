"""All changes to the DMA go through these functions. Each one checks access and writes the audit log."""

from dataclasses import dataclass, field

from django.db import transaction
from django.utils import timezone

from access.policy import Action, require
from audit.models import AuditAction
from audit.services import record
from core.texts import t

from .catalogue import catalogue_for
from .models import (
    IRO,
    AssessmentStatus,
    EntitySpecificTopic,
    MaterialityAssessment,
    SubTopic,
    SubTopicAssessment,
    group_assessment,
    uses_unit_dma,
)

SCORES = range(1, 6)


class DMARuleError(ValueError):
    """Raised with a language-file key."""


def target_of(assessment):
    """Who the access rules are asked about: the sub-consolidation of a DMA scope, the entity with its own DMA (step 84b),
    else the group (step 85)."""
    return assessment.unit if assessment.unit_id else assessment.entity if assessment.entity_id else assessment.group


def _require(actor, action, assessment):
    return require(actor, action, target_of(assessment), assessment.period)


def _not_derived(assessment):
    """With DMA scopes, the DMA of the group follows from the DMAs of the sub-holdings (step 86): it is not filled in."""
    if is_derived(assessment):
        raise DMARuleError("dma.error.group_is_derived")


def is_derived(assessment) -> bool:
    """The DMA of the top when the group has DMAs of its parts: it follows from them (step 86)."""
    return assessment.unit_id is None and assessment.entity_id is None and uses_unit_dma(assessment.group)


def owner_label(assessment):
    node = assessment.unit or assessment.entity
    return node.label if node is not None else assessment.group.name


def iros_of(items):
    """The IROs of these items. An item of the derived top DMA has none of its own: its IROs are those of the material
    items of the DMAs it comes from (step 86). Ordered like the items."""
    items = list(items)
    ids = [i.id for i in items]
    sources = list(SubTopicAssessment.derived_from.through.objects.filter(from_subtopicassessment_id__in=ids)
                   .values_list("to_subtopicassessment_id", flat=True))
    return (IRO.objects.filter(item_id__in=ids + sources)
            .select_related("item__sub_topic__topic", "item__entity_specific_topic", "item__assessment__unit",
                            "item__assessment__entity")
            .order_by("item__sub_topic__topic__order", "item__sub_topic__order", "item_id", "id"))


def covers_labels(item):
    """For a material item of the derived top that is not for all entities: the DMAs it comes from (step 86), for the line
    'Covers the entities of: ...'. Empty for every other item."""
    if item.applies_to_all:
        return []
    return sorted({owner_label(s.assessment) for s in item.derived_from.select_related("assessment__unit", "assessment__entity",
                                                                                        "assessment__group")})


def node_assessments(period):
    """Every DMA of a part of the group in this period (sub-holdings and entities), with its owner."""
    return list(MaterialityAssessment.objects.filter(period=period).exclude(unit__isnull=True, entity__isnull=True)
                .select_related("unit", "entity", "group").order_by("unit__name", "entity__name"))


def required_parts(group, period):
    """The DMAs that must be approved before the top can be: those of DMA scopes that cover at least one active entity, and
    those of active entities with their own DMA (step 86). Returns (label, assessment or None) pairs."""
    from core.workflow import dma_scopes
    from tenancy.structure import dma_coverage

    out = []
    rows = {(a.unit_id, a.entity_id): a for a in node_assessments(period)}
    for unit in dma_scopes(group):
        _, entity_ids = dma_coverage(unit)
        if group.entities.filter(id__in=entity_ids, is_active=True).exists():
            out.append((unit.label, rows.get((unit.id, None))))
    for entity in group.entities.filter(own_dma=True, is_active=True).order_by("name"):
        out.append((entity.label, rows.get((None, entity.id))))
    return out


def derived_preview(period):
    """Per sub-topic: the scores in every DMA of a part, the highest scores and the outcome with the shared thresholds.
    Read only; the same rule as the approval (step 86)."""
    group_row = group_assessment(period)
    parts = node_assessments(period)
    if group_row is None or not parts:
        return []
    by_code = {}
    for part in parts:
        for item in part.items.select_related("sub_topic__topic").filter(sub_topic__isnull=False):
            by_code.setdefault(item.sub_topic_id, {"sub_topic": item.sub_topic, "parts": []})["parts"].append({
                "label": owner_label(part), "approved": part.is_approved, "impact": item.impact_score,
                "financial": item.financial_score, "material": item_is_material(item, part)})
    out = []
    for entry in sorted(by_code.values(), key=lambda e: (e["sub_topic"].topic.order, e["sub_topic"].order)):
        approved = [p for p in entry["parts"] if p["approved"] and p["impact"] is not None]
        impact = max((p["impact"] for p in approved), default=None)
        financial = max((p["financial"] for p in approved), default=None)
        out.append({**entry, "impact": impact, "financial": financial,
                    "material": is_material(impact, financial, group_row.impact_threshold, group_row.financial_threshold)})
    return out


def _derive(actor, group_row):
    """Fill the DMA of the top from the approved DMAs of the parts (step 86, SPEC 5.2). Deterministic: per sub-topic the
    highest impact score and the highest financial score; "applies to" is, per entity, the DMA that applies to it, plus
    the entities without a DMA of their own (they follow the top); the IROs stay with the parts (derived_from)."""
    from tenancy.models import Entity

    period, group = group_row.period, group_row.group
    missing = [label for label, a in required_parts(group, period) if a is None or not a.is_approved]
    if missing:
        raise DMARuleError("dma.error.parts_not_approved")
    parts = [a for a in node_assessments(period) if a.is_approved]
    if not parts:
        raise DMARuleError("dma.error.parts_not_approved")
    following_top = {e.id for e in Entity.objects.filter(group=group).select_related("unit") if e.dma_owner is None}
    all_ids = set(group.entities.values_list("id", flat=True))
    # remove an earlier derivation (after a reopen); the derived rows have no IROs of their own
    old = list(group_row.items.all())
    for item in old:
        item.derived_from.clear()
    est_ids = [i.entity_specific_topic_id for i in old if i.entity_specific_topic_id]
    SubTopicAssessment.objects.filter(pk__in=[i.pk for i in old]).delete()
    EntitySpecificTopic.objects.filter(pk__in=est_ids).delete()

    def scope_ids(part, item):
        record_ = {r["code"]: r for r in (part.approval_record or {}).get("results", [])}
        return scope_entity_ids(group, record_.get(item.code, {}).get("scope"))

    def save(item, sources, impact, financial, entities):
        names = ", ".join(f"{owner_label(p)} ({i.impact_score}, {i.financial_score})" for p, i in sources)
        item.impact_score, item.financial_score = impact, financial
        item.justification = t("dma.derived.justification", parts=names)
        covered = set(entities) | following_top if item_is_material(item, group_row) else set()
        item.applies_to_all = not covered or covered >= all_ids
        item.updated_by = actor
        item.save()
        if not item.applies_to_all:
            item.applies_to_entities.set(sorted(covered))
        item.derived_from.set([i.pk for p, i in sources if item_is_material(i, p)])

    sub_topics = SubTopic.objects.filter(topic__catalogue=group_row.catalogue)
    part_items = {p.pk: {i.sub_topic_id: i for i in p.items.filter(sub_topic__isnull=False)} for p in parts}
    for sub_topic in sub_topics:
        sources = [(p, part_items[p.pk][sub_topic.id]) for p in parts if sub_topic.id in part_items[p.pk]]
        if not sources:
            continue
        entities = set()
        for p, i in sources:
            if item_is_material(i, p):
                entities |= scope_ids(p, i)
        save(SubTopicAssessment(assessment=group_row, sub_topic=sub_topic), sources,
             max(i.impact_score for _, i in sources), max(i.financial_score for _, i in sources), entities)
    for p in parts:  # entity-specific topics of a part come over one by one, named with their part
        for i in p.items.filter(entity_specific_topic__isnull=False).select_related("entity_specific_topic"):
            topic = EntitySpecificTopic.objects.create(assessment=group_row, name=f"{owner_label(p)}: {i.entity_specific_topic.name}"[:200],
                                                       description=i.entity_specific_topic.description)
            save(SubTopicAssessment(assessment=group_row, entity_specific_topic=topic), [(p, i)], i.impact_score, i.financial_score,
                 scope_ids(p, i) if item_is_material(i, p) else set())





def _check_score(value, key):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value not in SCORES:
        raise DMARuleError(key)
    return value


def is_material(impact_score, financial_score, impact_threshold, financial_threshold):
    """Double materiality: material when at least one score reaches its threshold. None when not scored yet."""
    if impact_score is None or financial_score is None:
        return None
    return impact_score >= impact_threshold or financial_score >= financial_threshold


def item_is_material(item, assessment=None):
    assessment = assessment or item.assessment
    return is_material(item.impact_score, item.financial_score, assessment.impact_threshold, assessment.financial_threshold)


def _item_snapshot(item):
    return {"impact_score": item.impact_score, "financial_score": item.financial_score, "justification": item.justification}


def scope_of(item):
    """The "applies to" choice as plain data, as stored in the approval record and the data request."""
    if item.applies_to_all:
        return {"all": True, "units": [], "entities": []}
    return {
        "all": False,
        "units": sorted(item.applies_to_units.values_list("id", flat=True)),
        "entities": sorted(item.applies_to_entities.values_list("id", flat=True)),
    }


def scope_entity_ids(group, scope):
    """Entity ids a stored scope covers today. A unit covers every entity under it, also ones added later."""
    from tenancy.structure import entity_ids_in_units

    if scope is None or scope.get("all", True):
        return set(group.entities.values_list("id", flat=True))
    ids = set(group.entities.filter(id__in=scope.get("entities", [])).values_list("id", flat=True))
    return ids | entity_ids_in_units(group, scope.get("units", []))


def scope_covers(group_id, scope, entity) -> bool:
    """True when a stored scope covers this entity today; the same answer as `entity.id in scope_entity_ids(...)`.
    The default scope (all entities) needs no database read, because a page asks this for every sub-topic (SPEC 8)."""
    if entity.group_id != group_id:
        return False
    if scope is None or scope.get("all", True):
        return True
    return entity.id in scope_entity_ids(entity.group, scope)


def scope_limits(unit):
    """Ids of the units and entities a sub-holding DMA may point to: what the DMA scope covers (step 85b), that is the
    sub-holding and everything under it and under the sub-consolidations that follow it, except DMA scopes inside it and
    entities with their own DMA."""
    from tenancy.structure import dma_coverage

    return dma_coverage(unit)


def covered_scope(assessment):
    """The default "applies to" of a DMA of one node as plain data: the entities that DMA covers. For the DMA of the
    group the default stays "all" (step 85b)."""
    if assessment.entity_id:
        return {"all": False, "units": [], "entities": [assessment.entity_id]}
    if assessment.unit_id:
        unit_ids, entity_ids = scope_limits(assessment.unit)
        return {"all": False, "units": sorted(unit_ids), "entities": sorted(entity_ids)}
    return {"all": True, "units": [], "entities": []}


def _scope_for_record(assessment, item):
    """The scope stored in the approval record. A default scope of a sub-holding or entity DMA is written out as the
    nodes it covers on the day of approval, so the data request never reads "all" for a part of the group (step 85b)."""
    return covered_scope(assessment) if item.applies_to_all else scope_of(item)


def _scope_snapshot(item):
    scope = scope_of(item)
    if scope["all"]:
        return {"applies_to": "all"}
    return {
        "applies_to_units": sorted(item.applies_to_units.values_list("name", flat=True)),
        "applies_to_entities": sorted(item.applies_to_entities.values_list("name", flat=True)),
    }


@transaction.atomic
def set_scope(actor, item, applies_to_all, units=(), entities=()):
    """Choose for which entities a sub-topic applies. Only units and entities of the same group."""
    assessment = item.assessment
    _require(actor, Action.EDIT_DMA, assessment)
    _not_derived(assessment)
    units, entities = list(units), list(entities)
    if any(u.group_id != assessment.group_id for u in units) or any(e.group_id != assessment.group_id for e in entities):
        raise DMARuleError("dma.scope.error.other_group")
    if assessment.entity_id:  # the DMA of one entity only covers that entity (step 84b)
        if units or any(e.id != assessment.entity_id for e in entities):
            raise DMARuleError("dma.scope.error.outside_unit")
    if assessment.unit_id:  # the DMA of a sub-holding only covers the entities of that sub-holding (and those following it)
        allowed_units, allowed_entities = scope_limits(assessment.unit)
        if any(u.id not in allowed_units for u in units) or any(e.id not in allowed_entities for e in entities):
            raise DMARuleError("dma.scope.error.outside_unit")
    if not applies_to_all and not units and not entities:
        raise DMARuleError("dma.scope.error.empty")
    item = SubTopicAssessment.objects.select_for_update().get(pk=item.pk)
    old = _scope_snapshot(item)
    item.applies_to_all = bool(applies_to_all)
    item.updated_by = actor
    item.save(update_fields=["applies_to_all", "updated_by", "updated_at"])
    item.applies_to_units.set([] if applies_to_all else units)
    item.applies_to_entities.set([] if applies_to_all else entities)
    record(AuditAction.UPDATE, actor=actor, obj=item, old=old, new=_scope_snapshot(item))
    return item


def _iro_snapshot(iro):
    return {
        "item": iro.item.code,
        "description": iro.description,
        "iro_type": iro.iro_type,
        "actuality": iro.actuality,
        "effect": iro.effect,
        "value_chain_location": iro.value_chain_location,
        "time_horizon": iro.time_horizon,
    }


def _create_assessment(actor, group, period, unit, catalogue, thresholds=None, with_items=True, entity=None):
    assessment = MaterialityAssessment(group=group, period=period, unit=unit, entity=entity, catalogue=catalogue)
    if thresholds:
        assessment.impact_threshold, assessment.financial_threshold = thresholds
    assessment.full_clean()
    assessment.save()
    sub_topics = SubTopic.objects.filter(topic__catalogue=catalogue)
    if with_items:
        SubTopicAssessment.objects.bulk_create([SubTopicAssessment(assessment=assessment, sub_topic=s) for s in sub_topics])
    record(
        AuditAction.CREATE,
        actor=actor,
        obj=assessment,
        new={
            "period": period.name,
            "unit": unit.label if unit else None,
            "entity": entity.label if entity else None,
            "catalogue": str(catalogue),
            "impact_threshold": assessment.impact_threshold,
            "financial_threshold": assessment.financial_threshold,
            "sub_topics": sub_topics.count() if with_items else 0,
        },
    )
    return assessment


def _ensure_group_row(actor, group, period):
    """With DMA scopes the group has one row without sub-topics. It holds the thresholds shared by all sub-holdings, until
    the DMA of the group is derived from the sub-holdings (step 86)."""
    existing = group_assessment(period)
    if existing is not None:
        return existing
    catalogue = catalogue_for(period)
    if catalogue is None:
        raise DMARuleError("dma.error.no_catalogue")
    return _create_assessment(actor, group, period, None, catalogue, with_items=False)


@transaction.atomic
def start_assessment(actor, group, period, unit=None, entity=None):
    """Start the DMA of the group, of one DMA scope (step 85) or of one entity with its own DMA (step 84b). With DMA scopes
    or such entities the group has no DMA to fill in."""
    if entity is not None:
        if entity.group_id != group.id or not entity.own_dma:
            raise DMARuleError("dma.error.not_a_scope")
        require(actor, Action.EDIT_DMA, entity, period)
        existing = MaterialityAssessment.objects.filter(period=period, entity=entity).first()
        if existing is not None:
            return existing
        group_row = _ensure_group_row(actor, group, period)
        return _create_assessment(actor, group, period, None, group_row.catalogue,
                                  (group_row.impact_threshold, group_row.financial_threshold), entity=entity)
    if unit is not None:
        if unit.group_id != group.id:
            raise DMARuleError("dma.scope.error.other_group")
        require(actor, Action.EDIT_DMA, unit, period)
        existing = MaterialityAssessment.objects.filter(period=period, unit=unit).first()
        if existing is not None:
            return existing
        group_row = _ensure_group_row(actor, group, period)
        return _create_assessment(actor, group, period, unit, group_row.catalogue,
                                  (group_row.impact_threshold, group_row.financial_threshold))
    require(actor, Action.EDIT_DMA, group, period)
    existing = group_assessment(period)
    if uses_unit_dma(group):
        if existing is not None:
            return existing
        raise DMARuleError("dma.error.group_is_derived")
    if existing is not None:
        return existing
    catalogue = catalogue_for(period)
    if catalogue is None:
        raise DMARuleError("dma.error.no_catalogue")
    return _create_assessment(actor, group, period, None, catalogue)


@transaction.atomic
def set_thresholds(actor, assessment, impact_threshold, financial_threshold):
    """One pair of thresholds for the whole group (step 85). They belong to the DMA of the group; a sub-holding DMA gets
    the same pair, and they cannot change while one of those is approved."""
    if assessment.unit_id or assessment.entity_id:
        raise DMARuleError("dma.unit.thresholds_group")
    _require(actor, Action.EDIT_DMA, assessment)
    _check_score(impact_threshold, "dma.error.threshold_range")
    _check_score(financial_threshold, "dma.error.threshold_range")
    if impact_threshold is None or financial_threshold is None:
        raise DMARuleError("dma.error.threshold_range")
    assessment = MaterialityAssessment.objects.select_for_update().get(pk=assessment.pk)
    unit_rows = list(MaterialityAssessment.objects.select_for_update().filter(period=assessment.period)
                     .exclude(pk=assessment.pk))  # every DMA of a sub-holding or an entity
    if any(u.is_approved for u in unit_rows):
        raise DMARuleError("dma.error.thresholds_locked")
    old = {"impact_threshold": assessment.impact_threshold, "financial_threshold": assessment.financial_threshold}
    assessment.impact_threshold = impact_threshold
    assessment.financial_threshold = financial_threshold
    assessment.save(update_fields=["impact_threshold", "financial_threshold"])
    new = {"impact_threshold": impact_threshold, "financial_threshold": financial_threshold}
    record(AuditAction.UPDATE, actor=actor, obj=assessment, old=old, new=new)
    for row in unit_rows:  # the same pair for every sub-holding, so each DMA reads its own row
        row.impact_threshold, row.financial_threshold = impact_threshold, financial_threshold
        row.save(update_fields=["impact_threshold", "financial_threshold"])
        record(AuditAction.UPDATE, actor=actor, obj=row, old=old, new=new, reason="Thresholds of the group changed.")
    return assessment


@transaction.atomic
def set_group_thresholds(actor, group, period, impact_threshold, financial_threshold):
    """Set the shared thresholds of a group with DMA scopes before any sub-holding has started (creates the group row)."""
    require(actor, Action.EDIT_DMA, group, period)
    row = _ensure_group_row(actor, group, period)
    return set_thresholds(actor, row, impact_threshold, financial_threshold)


@transaction.atomic
def assess_item(actor, item, impact_score, financial_score, justification):
    assessment = item.assessment
    _require(actor, Action.EDIT_DMA, assessment)
    _check_score(impact_score, "dma.error.score_range")
    _check_score(financial_score, "dma.error.score_range")
    if impact_score is None or financial_score is None:
        raise DMARuleError("dma.error.score_range")
    _not_derived(assessment)
    justification = (justification or "").strip()
    if not justification:
        raise DMARuleError("dma.error.justification_required")
    item = SubTopicAssessment.objects.select_for_update().get(pk=item.pk)
    old = _item_snapshot(item)
    item.impact_score, item.financial_score, item.justification = impact_score, financial_score, justification
    item.updated_by = actor
    item.save()
    record(AuditAction.UPDATE, actor=actor, obj=item, old=old, new=_item_snapshot(item))
    return item


@transaction.atomic
def add_entity_specific_topic(actor, assessment, name, description):
    _require(actor, Action.EDIT_DMA, assessment)
    _not_derived(assessment)
    name, description = (name or "").strip(), (description or "").strip()
    if not name or not description:
        raise DMARuleError("dma.error.entity_specific_fields")
    topic = EntitySpecificTopic.objects.create(assessment=assessment, name=name, description=description)
    item = SubTopicAssessment.objects.create(assessment=assessment, entity_specific_topic=topic)
    record(AuditAction.CREATE, actor=actor, obj=topic, new={"name": name, "description": description})
    return item


@transaction.atomic
def add_iro(actor, item, **fields):
    assessment = item.assessment
    _require(actor, Action.EDIT_DMA, assessment)
    _not_derived(assessment)
    iro = IRO(item=item, **fields)
    iro.description = (iro.description or "").strip()
    if not iro.description:
        raise DMARuleError("dma.iro.error.description_required")
    from django.core.exceptions import ValidationError

    try:
        iro.full_clean()
    except ValidationError as exc:
        messages = [m for msgs in exc.message_dict.values() for m in msgs]
        key = next((m for m in messages if m.startswith("dma.")), "dma.iro.error.invalid")
        raise DMARuleError(key) from exc
    iro.save()
    record(AuditAction.CREATE, actor=actor, obj=iro, new=_iro_snapshot(iro))
    return iro


@transaction.atomic
def delete_iro(actor, iro):
    assessment = iro.item.assessment
    _require(actor, Action.EDIT_DMA, assessment)
    record(AuditAction.DELETE, actor=actor, obj=iro, old=_iro_snapshot(iro))
    iro.delete()


def scale_descriptions():
    return {
        "impact": {str(n): t(f"dma.scale.impact.{n}") for n in SCORES},
        "financial": {str(n): t(f"dma.scale.financial.{n}") for n in SCORES},
    }


@dataclass
class TopicResult:
    code: str
    name: str
    items: list = field(default_factory=list)

    @property
    def is_material(self):
        return any(r["material"] for r in self.items)


def results(assessment):
    """Per topic: every item with its scores and whether it is material. Entity-specific topics come last."""
    items = (
        assessment.items.select_related("sub_topic__topic", "entity_specific_topic")
        .prefetch_related("iros")
        .order_by("sub_topic__topic__order", "sub_topic__order", "entity_specific_topic_id")
    )
    topics: dict[str, TopicResult] = {}
    for item in items:
        if item.sub_topic_id:
            key, name = item.sub_topic.topic.code, item.sub_topic.topic.name
        else:
            key, name = "ES", t("dma.entity_specific.topic_name")
        topic = topics.setdefault(key, TopicResult(code=key, name=name))
        topic.items.append(
            {
                "item": item,
                "code": item.code,
                "name": item.name,
                "impact": item.impact_score,
                "financial": item.financial_score,
                "material": bool(item_is_material(item, assessment)),
                "scored": item.impact_score is not None and item.financial_score is not None,
                "complete": item.is_complete,
                "iro_count": len(item.iros.all()),
            }
        )
    return list(topics.values())


def matrix(assessment):
    """5 x 5 grid. Rows: impact score 5 down to 1. Columns: financial score 1 to 5. Each cell lists item codes."""
    cells = {(i, f): [] for i in SCORES for f in SCORES}
    for item in assessment.items.select_related("sub_topic"):
        if item.impact_score is not None and item.financial_score is not None:
            cells[(item.impact_score, item.financial_score)].append(item.code)
    rows = []
    for i in reversed(SCORES):
        row = []
        for f in SCORES:
            row.append(
                {
                    "impact": i,
                    "financial": f,
                    "codes": cells[(i, f)],
                    "material": i >= assessment.impact_threshold or f >= assessment.financial_threshold,
                }
            )
        rows.append({"impact": i, "cells": row})
    return rows


@transaction.atomic
def approve(actor, assessment):
    _require(actor, Action.APPROVE_DMA, assessment)
    assessment = MaterialityAssessment.objects.select_for_update().get(pk=assessment.pk)
    if is_derived(assessment):
        _derive(actor, assessment)
    incomplete = [item.code for item in assessment.items.select_related("sub_topic") if not item.is_complete]
    if incomplete:
        raise DMARuleError("dma.error.incomplete")
    snapshot = {
        "scale": scale_descriptions(),
        "impact_threshold": assessment.impact_threshold,
        "financial_threshold": assessment.financial_threshold,
        "catalogue": {"esrs_version": assessment.catalogue.esrs_version, "file_sha256": assessment.catalogue.file_sha256},
        "results": [
            {"code": r["code"], "impact": r["impact"], "financial": r["financial"], "material": r["material"],
             **({"scope": _scope_for_record(assessment, r["item"])} if r["material"] else {})}
            for topic in results(assessment)
            for r in topic.items
        ],
    }
    assessment.status = AssessmentStatus.APPROVED
    assessment.approved_by = actor
    assessment.approved_at = timezone.now()
    assessment.approval_record = snapshot
    assessment.save(update_fields=["status", "approved_by", "approved_at", "approval_record"])
    record(AuditAction.APPROVE, actor=actor, obj=assessment, old={"status": "draft"}, new={"status": "approved", **snapshot})
    return assessment


@transaction.atomic
def reopen(actor, assessment, reason):
    reason = (reason or "").strip()
    if not reason:
        raise DMARuleError("submission.error.reason_required")
    _require(actor, Action.REOPEN_DMA, assessment)
    assessment = MaterialityAssessment.objects.select_for_update().get(pk=assessment.pk)
    assessment.status = AssessmentStatus.DRAFT
    assessment.reopened_by = actor
    assessment.reopened_at = timezone.now()
    assessment.reopen_reason = reason
    assessment.save(update_fields=["status", "reopened_by", "reopened_at", "reopen_reason"])
    record(AuditAction.REOPEN, actor=actor, obj=assessment, old={"status": "approved"}, new={"status": "draft"}, reason=reason)
    if assessment.unit_id or assessment.entity_id:  # step 86: the DMA of the top follows from this one, so it expires
        top = MaterialityAssessment.objects.select_for_update().filter(
            period=assessment.period, unit__isnull=True, entity__isnull=True, status=AssessmentStatus.APPROVED).first()
        if top is not None:
            note = t("dma.derived.expired", part=owner_label(assessment))
            top.status, top.reopened_by, top.reopened_at, top.reopen_reason = AssessmentStatus.DRAFT, actor, timezone.now(), note
            top.save(update_fields=["status", "reopened_by", "reopened_at", "reopen_reason"])
            record(AuditAction.REOPEN, actor=actor, obj=top, old={"status": "approved"}, new={"status": "draft"}, reason=note)
    return assessment
