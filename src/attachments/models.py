from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.db import models

from tenancy.models import Entity, ReportingPeriod, Tenant


class Attachment(models.Model):
    """An evidence file (invoice, logbook, minutes). The SHA-256 hash proves the file did not change."""

    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT, related_name="+")
    # Empty for group-level evidence, for example DMA workshop minutes.
    group = models.ForeignKey("tenancy.ReportingGroup", null=True, blank=True, on_delete=models.PROTECT, related_name="attachments")
    entity = models.ForeignKey(Entity, null=True, blank=True, on_delete=models.PROTECT, related_name="attachments")
    period = models.ForeignKey(ReportingPeriod, on_delete=models.PROTECT, related_name="attachments")
    linked_type = models.ForeignKey(ContentType, null=True, blank=True, on_delete=models.PROTECT)
    linked_id = models.CharField(max_length=64, blank=True)
    original_name = models.CharField(max_length=255)
    storage_key = models.CharField(max_length=500, unique=True)
    sha256 = models.CharField(max_length=64)
    size_bytes = models.PositiveBigIntegerField()
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                name="attachment_has_group_or_entity",
                condition=models.Q(group__isnull=False) | models.Q(entity__isnull=False),
            )
        ]

    def __str__(self):
        return self.original_name
