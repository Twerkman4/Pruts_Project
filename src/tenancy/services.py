from django.db import transaction

from access.policy import Action, require
from audit.models import AuditAction
from audit.services import record, snapshot

from .models import ConsolidationUnit, Entity, PeriodStatus, ReportingPeriod

ENTITY_FIELDS = ["name", "country", "local_currency", "legal_identifier", "is_active", "ownership_share", "parent_entity", "unit"]
UNIT_FIELDS = ["name", "parent"]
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


class PeriodRuleError(ValueError):
    pass


@transaction.atomic
def set_period_status(actor, period, status):
    require(actor, Action.MANAGE_PERIODS, period.group)
    if status not in PeriodStatus.values:
        raise PeriodRuleError("period.error.unknown_status")
    if status == PeriodStatus.OPEN and period.group.periods.filter(status=PeriodStatus.OPEN).exclude(pk=period.pk).exists():
        raise PeriodRuleError("period.error.one_open")
    old = snapshot(period, PERIOD_FIELDS)
    period.status = status
    period.save(update_fields=["status"])
    record(AuditAction.UPDATE, actor=actor, obj=period, old=old, new=snapshot(period, PERIOD_FIELDS))
    return period


# Consolidation tree (SPEC 5.1) ------------------------------------------------------------------------

@transaction.atomic
def create_unit(actor, group, name, parent=None):
    require(actor, Action.MANAGE_ENTITIES, group)
    unit = ConsolidationUnit(group=group, name=(name or "").strip(), parent=parent)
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
        setattr(unit, name, value.strip() if name == "name" else value)
    unit.full_clean()
    unit.save()
    record(AuditAction.UPDATE, actor=actor, obj=unit, old=old, new=snapshot(unit, UNIT_FIELDS))
    return unit


GROUP_FIELDS = ["name", "country", "reporting_currency", "consolidation_approach"]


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
