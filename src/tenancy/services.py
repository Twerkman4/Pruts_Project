from django.db import transaction

from access.policy import Action, require
from audit.models import AuditAction
from audit.services import record, snapshot
from core.texts import t

from .models import ConsolidationUnit, Entity, PeriodStatus, ReportingPeriod, UnitProcess

ENTITY_FIELDS = ["name", "code", "country", "local_currency", "legal_identifier", "is_active", "ownership_share", "unit", "own_dma"]
UNIT_FIELDS = ["name", "code", "process", "parent", "dma_from"]
PERIOD_FIELDS = ["name", "start_date", "end_date", "status", "esrs_version"]


@transaction.atomic
def create_entity(actor, group, **fields):
    require(actor, Action.MANAGE_ENTITIES, group)
    entity = Entity(group=group, **fields)
    entity.full_clean()
    entity.save()
    record(AuditAction.CREATE, actor=actor, obj=entity, new=snapshot(entity, ENTITY_FIELDS))
    return entity


@transaction.atomic
def update_entity(actor, entity, **fields):
    require(actor, Action.MANAGE_ENTITIES, entity.group)
    old = snapshot(entity, ENTITY_FIELDS)
    for name, value in fields.items():
        if name not in ENTITY_FIELDS:
            raise ValueError(f"Field {name} cannot be changed here.")
        setattr(entity, name, value)
    if old["own_dma"] and not entity.own_dma and entity.materiality_assessments.exists():  # step 85b
        from django.core.exceptions import ValidationError

        raise ValidationError({"own_dma": t("consolidation.error.own_dma_has_dma")})
    entity.full_clean()
    entity.save()
    record(AuditAction.UPDATE, actor=actor, obj=entity, old=old, new=snapshot(entity, ENTITY_FIELDS))
    return entity


@transaction.atomic
def create_period(actor, group, **fields):
    require(actor, Action.MANAGE_PERIODS, group)
    period = ReportingPeriod(group=group, **fields)
    period.full_clean()
    period.save()
    record(AuditAction.CREATE, actor=actor, obj=period, new=snapshot(period, PERIOD_FIELDS))
    return period


MAX_OPEN_PERIODS = 2


class PeriodRuleError(ValueError):
    pass


@transaction.atomic
def set_period_status(actor, period, status):
    require(actor, Action.MANAGE_PERIODS, period.group)
    if status not in PeriodStatus.values:
        raise PeriodRuleError("period.error.unknown_status")
    # Step 66: at most two periods open at the same time, so a group can still change the previous period (for
    # example its comparative figures) while the new one is open. Rights and locks stay per period.
    if status == PeriodStatus.OPEN and period.group.periods.filter(status=PeriodStatus.OPEN).exclude(pk=period.pk).count() >= MAX_OPEN_PERIODS:
        raise PeriodRuleError("period.error.max_open")
    old = snapshot(period, PERIOD_FIELDS)
    period.status = status
    period.save(update_fields=["status"])
    record(AuditAction.UPDATE, actor=actor, obj=period, old=old, new=snapshot(period, PERIOD_FIELDS))
    return period


# Consolidation tree (SPEC 5.1) ------------------------------------------------------------------------

@transaction.atomic
def create_unit(actor, group, name, parent=None, code="", process=UnitProcess.NONE, dma_from=None):
    require(actor, Action.MANAGE_ENTITIES, group)
    unit = ConsolidationUnit(group=group, name=(name or "").strip(), parent=parent, code=(code or "").strip(), process=process,
                              dma_from=dma_from)
    unit.full_clean()
    unit.save()
    record(AuditAction.CREATE, actor=actor, obj=unit, new=snapshot(unit, UNIT_FIELDS))
    return unit


@transaction.atomic
def update_unit(actor, unit, **fields):
    require(actor, Action.MANAGE_ENTITIES, unit.group)
    unit = ConsolidationUnit.objects.select_for_update().get(pk=unit.pk)
    old = snapshot(unit, UNIT_FIELDS)
    for name, value in fields.items():
        if name not in UNIT_FIELDS:
            raise ValueError(f"Field {name} cannot be changed here.")
        setattr(unit, name, value.strip() if name in ("name", "code") else value)
    if old["process"] == UnitProcess.DMA_SCOPE and unit.process != UnitProcess.DMA_SCOPE and unit.role_assignments.exists():
        from django.core.exceptions import ValidationError

        raise ValidationError({"process": t("consolidation.error.process_has_managers")})  # step 84
    unit.full_clean()
    unit.save()
    record(AuditAction.UPDATE, actor=actor, obj=unit, old=old, new=snapshot(unit, UNIT_FIELDS))
    return unit


@transaction.atomic
def move_in_structure(actor, group, node: str, target: str):
    """Step 53 (SPEC 5.1): move an entity ("e<id>") or a sub-consolidation ("u<id>") under another sub-consolidation
    ("u<id>") or directly under the group ("g"). Only nodes of this group are found; the model checks refuse a unit
    under itself or under one of its own children. Logged as an update of the entity or unit."""
    from django.core.exceptions import ValidationError

    require(actor, Action.MANAGE_ENTITIES, group)
    invalid = ValidationError({"__all__": t("consolidation.error.move_invalid")})
    target_unit = None
    if target != "g":
        if not target.startswith("u") or not target[1:].isdigit():
            raise invalid
        target_unit = ConsolidationUnit.objects.filter(group=group, pk=int(target[1:])).first()
        if target_unit is None:
            raise invalid
    if node[:1] == "e" and node[1:].isdigit():
        entity = Entity.objects.filter(group=group, pk=int(node[1:])).first()
        if entity is None:
            raise invalid
        return update_entity(actor, entity, unit=target_unit)
    if node[:1] == "u" and node[1:].isdigit():
        unit = ConsolidationUnit.objects.filter(group=group, pk=int(node[1:])).first()
        if unit is None:
            raise invalid
        return update_unit(actor, unit, parent=target_unit)
    raise invalid


GROUP_FIELDS = ["name", "code", "country", "reporting_currency", "consolidation_approach"]


@transaction.atomic
def update_group_settings(actor, group, **fields):
    """The group settings (SPEC 8, step 40): only the group admin, only until a period is approved. Logged."""
    require(actor, Action.MANAGE_GROUP_SETTINGS, group)
    old = snapshot(group, GROUP_FIELDS)
    for name, value in fields.items():
        if name not in GROUP_FIELDS:
            raise ValueError(f"Field {name} cannot be changed here.")
        setattr(group, name, value)
    group.full_clean()
    group.save()
    record(AuditAction.UPDATE, actor=actor, obj=group, old=old, new=snapshot(group, GROUP_FIELDS))
    return group
