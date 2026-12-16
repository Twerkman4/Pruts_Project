import hashlib
import uuid

from django.contrib.contenttypes.models import ContentType
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction

from access.policy import Action, current_period, entered_for_entity_note, require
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
    require(actor, Action.EDIT_ENTITY_DATA, entity, period, theme=_theme(linked))
    content = uploaded_file.read()
    if len(content) > MAX_SIZE_BYTES:
        raise AttachmentTooLarge("attachment.error.too_large")
    digest = hashlib.sha256(content).hexdigest()
    key = f"tenant-{entity.group.tenant_id}/entity-{entity.id}/period-{period.id}/{uuid.uuid4().hex}"
    saved_key = default_storage.save(key, ContentFile(content))
    attachment = Attachment.objects.create(
        tenant=entity.group.tenant,
        group=entity.group,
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
        reason=entered_for_entity_note(actor, entity),
    )
    return attachment


def _save_file(uploaded_file, key_prefix):
    content = uploaded_file.read()
    if len(content) > MAX_SIZE_BYTES:
        raise AttachmentTooLarge("attachment.error.too_large")
    digest = hashlib.sha256(content).hexdigest()
    saved_key = default_storage.save(f"{key_prefix}/{uuid.uuid4().hex}", ContentFile(content))
    return content, digest, saved_key


@transaction.atomic
def store_group_attachment(actor, group, period, uploaded_file, linked):
    """Group-level evidence for the DMA. Only while the DMA may be edited. The DMA of a sub-holding is checked against it."""
    require(actor, Action.EDIT_DMA, getattr(linked, "unit", None) or group, period)
    content, digest, saved_key = _save_file(uploaded_file, f"tenant-{group.tenant_id}/group-{group.id}/period-{period.id}")
    attachment = Attachment.objects.create(
        tenant=group.tenant,
        group=group,
        entity=None,
        period=period,
        linked_type=ContentType.objects.get_for_model(linked),
        linked_id=str(linked.pk),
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


def _theme(linked):
    """The theme whose lock applies to evidence (step 32): that of the answer it belongs to. Other evidence counts as
    profile data, which is locked while any theme is submitted."""
    from datarequests.models import Answer

    if isinstance(linked, Answer):
        from datarequests.services import theme_of

        return theme_of(linked.requested_question.question)
    return None


def _linked_object(attachment):
    if attachment.linked_type_id is None or not attachment.linked_id:
        return None
    return attachment.linked_type.model_class().objects.filter(pk=attachment.linked_id).first()


def attachments_for(obj):
    return Attachment.objects.filter(linked_type=ContentType.objects.get_for_model(obj), linked_id=str(obj.pk)).order_by("id")


@transaction.atomic
def delete_attachment(actor, attachment):
    """Allowed only while the data it belongs to is not locked. After submission or approval, evidence stays."""
    if attachment.entity_id:
        require(actor, Action.EDIT_ENTITY_DATA, attachment.entity, attachment.period, theme=_theme(_linked_object(attachment)))
    else:
        require(actor, Action.EDIT_DMA, getattr(_linked_object(attachment), "unit", None) or attachment.group, attachment.period)
    old = {"name": attachment.original_name, "sha256": attachment.sha256, "storage_key": attachment.storage_key}
    key = attachment.storage_key
    note = entered_for_entity_note(actor, attachment.entity) if attachment.entity_id else ""
    record(AuditAction.DELETE, actor=actor, obj=attachment, old=old, reason=note)
    attachment.delete()
    transaction.on_commit(lambda: default_storage.delete(key))


def verify_attachment(attachment) -> bool:
    """True when the stored file still matches the hash taken at upload."""
    with default_storage.open(attachment.storage_key, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest() == attachment.sha256
