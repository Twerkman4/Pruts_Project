import hashlib
import uuid

from django.contrib.contenttypes.models import ContentType
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction

from access.policy import Action, current_period, require
from audit.models import AuditAction
from audit.services import record

from .models import Attachment

MAX_SIZE_BYTES = 25 * 1024 * 1024


class AttachmentTooLarge(ValueError):
    pass


@transaction.atomic
def store_attachment(actor, entity, uploaded_file, period=None, linked=None):
    """Store an evidence file. Only people who may edit the entity's data, and only while it is not locked."""
    period = period or current_period(entity.group)
    require(actor, Action.EDIT_ENTITY_DATA, entity, period)
    content = uploaded_file.read()
    if len(content) > MAX_SIZE_BYTES:
        raise AttachmentTooLarge("attachment.error.too_large")
    digest = hashlib.sha256(content).hexdigest()
    key = f"tenant-{entity.group.tenant_id}/entity-{entity.id}/period-{period.id}/{uuid.uuid4().hex}"
    saved_key = default_storage.save(key, ContentFile(content))
    attachment = Attachment.objects.create(
        tenant=entity.group.tenant,
        entity=entity,
        period=period,
        linked_type=ContentType.objects.get_for_model(linked) if linked is not None else None,
        linked_id=str(linked.pk) if linked is not None else "",
        original_name=getattr(uploaded_file, "name", "file")[:255],
        storage_key=saved_key,
        sha256=digest,
        size_bytes=len(content),
        uploaded_by=actor,
    )
    record(
        AuditAction.CREATE,
        actor=actor,
        obj=attachment,
        new={"name": attachment.original_name, "sha256": digest, "size_bytes": attachment.size_bytes},
    )
    return attachment


@transaction.atomic
def delete_attachment(actor, attachment):
    """Allowed only while the entity's data is not locked. After submission, evidence stays."""
    require(actor, Action.EDIT_ENTITY_DATA, attachment.entity, attachment.period)
    old = {"name": attachment.original_name, "sha256": attachment.sha256, "storage_key": attachment.storage_key}
    key = attachment.storage_key
    record(AuditAction.DELETE, actor=actor, obj=attachment, old=old)
    attachment.delete()
    transaction.on_commit(lambda: default_storage.delete(key))


def verify_attachment(attachment) -> bool:
    """True when the stored file still matches the hash taken at upload."""
    with default_storage.open(attachment.storage_key, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest() == attachment.sha256
