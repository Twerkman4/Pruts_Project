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


def record(action, *, actor=None, tenant=None, obj=None, old=None, new=None, reason="", actor_label=None):
    with transaction.atomic():
        lock_chain()
        last = AuditLogEntry.objects.order_by("-id").only("entry_hash").first()
        if tenant is None and actor is not None and getattr(actor, "is_authenticated", False):
            tenant = actor.tenant
        entry = AuditLogEntry(
            timestamp=timezone.now(),
            tenant=tenant,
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


def verify_chain() -> ChainCheck:
    """Recompute every hash. Detects changed entries and removed entries."""
    previous = GENESIS_HASH
    count = 0
    for entry in AuditLogEntry.objects.order_by("id").iterator():
        count += 1
        if entry.previous_hash != previous or compute_hash(entry) != entry.entry_hash:
            return ChainCheck(ok=False, checked=count, first_broken_id=entry.id)
        previous = entry.entry_hash
    return ChainCheck(ok=True, checked=count)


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
