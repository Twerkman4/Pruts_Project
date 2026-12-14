"""The only way to write to the audit log."""

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from django.db import connection, transaction
from django.utils import timezone

from .models import AuditLogEntry

GENESIS_HASH = "0" * 64
_ADVISORY_LOCK_KEY = 7_340_021  # serialises writers so the hash chain stays linear


def _json_default(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return str(value)


def normalise(value):
    """Make a value JSON-safe and stable (Decimals and dates become strings)."""
    if value is None:
        return None
    return json.loads(json.dumps(value, default=_json_default, sort_keys=True))


def compute_hash(entry: AuditLogEntry) -> str:
    payload = {
        "timestamp": entry.timestamp.isoformat(),
        "tenant": entry.tenant_id,
        "actor": entry.actor_id,
        "actor_label": entry.actor_label,
        "action": entry.action,
        "object_type": entry.object_type,
        "object_id": entry.object_id,
        "object_label": entry.object_label,
        "old_value": entry.old_value,
        "new_value": entry.new_value,
        "reason": entry.reason,
        "previous_hash": entry.previous_hash,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def lock_chain():
    """Take the audit lock now, until the end of the current transaction. Every audited change takes it when it writes
    its log entry, so while it is held no other audited change can commit. A long transaction that reads many rows and
    then writes (the calculation run) takes it first: it then reads a stable state and cannot deadlock with a change
    that holds the lock and waits for a row (load test, SPEC 8)."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [_ADVISORY_LOCK_KEY])


def group_id_of(obj):
    """The reporting group an audited object belongs to, or None (security audit F8). A group is its own group; an
    entity, period or other object reaches it through `group`, `entity` or `period`. Users have no single group."""
    if obj is None:
        return None
    from tenancy.models import ReportingGroup

    if isinstance(obj, ReportingGroup):
        return obj.pk
    if getattr(obj, "group_id", None):
        return obj.group_id
    for name in ("entity", "period"):
        related = getattr(obj, name, None) if hasattr(obj, f"{name}_id") else None
        if related is not None and getattr(related, "group_id", None):
            return related.group_id
    return None


def record(action, *, actor=None, tenant=None, obj=None, old=None, new=None, reason="", actor_label=None, group=None):
    with transaction.atomic():
        lock_chain()
        if tenant is None and actor is not None and getattr(actor, "is_authenticated", False):
            tenant = actor.tenant
        # One chain per tenant (security audit F4): the previous entry of the same tenant.
        last = AuditLogEntry.objects.filter(tenant=tenant).order_by("-id").only("entry_hash").first()
        entry = AuditLogEntry(
            timestamp=timezone.now(),
            tenant=tenant,
            group_id=group.pk if group is not None else group_id_of(obj),
            actor=actor if actor is not None and getattr(actor, "is_authenticated", False) else None,
            actor_label=actor_label or (actor.email if actor is not None and getattr(actor, "is_authenticated", False) else "system"),
            action=action,
            object_type=obj._meta.label if obj is not None else "",
            object_id=str(obj.pk) if obj is not None else "",
            object_label=str(obj)[:300] if obj is not None else "",
            old_value=normalise(old),
            new_value=normalise(new),
            reason=reason or "",
            previous_hash=last.entry_hash if last else GENESIS_HASH,
        )
        entry.entry_hash = compute_hash(entry)
        entry.save(force_insert=True)
        return entry


@dataclass
class ChainCheck:
    ok: bool
    checked: int
    first_broken_id: int | None = None


_ALL = object()


def verify_chain(tenant=_ALL) -> ChainCheck:
    """Recompute every hash. Detects changed entries and removed entries. There is one chain per tenant (entries
    without a tenant form their own chain). Without argument, all chains are checked (operator use); the audit page
    passes the own tenant."""
    entries = AuditLogEntry.objects.order_by("id")
    if tenant is not _ALL:
        entries = entries.filter(tenant=tenant)
    previous = {}
    count = 0
    for entry in entries.iterator():
        count += 1
        if entry.previous_hash != previous.get(entry.tenant_id, GENESIS_HASH) or compute_hash(entry) != entry.entry_hash:
            return ChainCheck(ok=False, checked=count, first_broken_id=entry.id)
        previous[entry.tenant_id] = entry.entry_hash
    return ChainCheck(ok=True, checked=count)


def entries_for_group(group):
    """The audit entries a group admin or auditor of this group may read (security audit F8): entries about this
    group's data, plus account events (login, password, roles) of users who have a role in this group."""
    from django.db.models import Q

    from accounts.models import RoleAssignment, User

    members = RoleAssignment.objects.filter(group=group).values("user_id")
    return AuditLogEntry.objects.filter(tenant=group.tenant).filter(
        Q(group=group)
        | Q(group__isnull=True, actor_id__in=members)
        | Q(group__isnull=True, object_type=User._meta.label, object_id__in=[str(u["user_id"]) for u in members])
    )


def snapshot(obj, fields):
    """Field values of a model instance, for old/new values in the log."""
    return {name: normalise(getattr(obj, name if not hasattr(obj, f"{name}_id") else f"{name}_id")) for name in fields}


def history(tenant, objects, limit=20):
    """Audit entries of one tenant about the given model instances, newest first (side panel 'History')."""
    from django.db.models import Q

    ids = {}
    for obj in objects:
        ids.setdefault(obj._meta.label, []).append(str(obj.pk))
    if not ids:
        return []
    match = Q()
    for label, pks in ids.items():
        match |= Q(object_type=label, object_id__in=pks)
    return list(AuditLogEntry.objects.filter(match, tenant=tenant).order_by("-id")[:limit])
