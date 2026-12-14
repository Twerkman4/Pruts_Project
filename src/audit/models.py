from django.conf import settings
from django.db import models


class AuditAction(models.TextChoices):
    CREATE = "create", "Create"
    UPDATE = "update", "Update"
    DELETE = "delete", "Delete"
    LOGIN = "login", "Login"
    LOGIN_FAILED = "login_failed", "Login failed"
    LOGOUT = "logout", "Logout"
    ROLE_ASSIGNED = "role_assigned", "Role assigned"
    ROLE_REMOVED = "role_removed", "Role removed"
    SUBMIT = "submit", "Submit"
    REOPEN = "reopen", "Reopen"
    APPROVE = "approve", "Approve"
    PASSWORD_CHANGED = "password_changed", "Password changed"
    PASSWORD_RESET = "password_reset", "Password reset"
    TWO_FACTOR_CONFIRMED = "two_factor_confirmed", "Two-factor confirmed"
    TWO_FACTOR_RESET = "two_factor_reset", "Two-factor reset"
    ACCESS_DENIED = "access_denied", "Access denied"
    EXPORT = "export", "Export"


class AuditLogEntry(models.Model):
    """Append-only. The database refuses UPDATE, DELETE and TRUNCATE on this table (see migration 0002).

    Each entry stores the hash of the previous entry, so a removed or changed entry can be detected.
    """

    timestamp = models.DateTimeField()
    tenant = models.ForeignKey("tenancy.Tenant", null=True, on_delete=models.PROTECT, related_name="+")
    group = models.ForeignKey("tenancy.ReportingGroup", null=True, on_delete=models.PROTECT, related_name="+")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+")
    actor_label = models.CharField(max_length=254, help_text="Email at the time of the action")
    action = models.CharField(max_length=32, choices=AuditAction.choices)
    object_type = models.CharField(max_length=100, blank=True)
    object_id = models.CharField(max_length=64, blank=True)
    object_label = models.CharField(max_length=300, blank=True)
    old_value = models.JSONField(null=True, blank=True)
    new_value = models.JSONField(null=True, blank=True)
    reason = models.TextField(blank=True)
    previous_hash = models.CharField(max_length=64)
    entry_hash = models.CharField(max_length=64, unique=True)

    class Meta:
        ordering = ["id"]
        indexes = [models.Index(fields=["tenant", "timestamp"]), models.Index(fields=["group", "timestamp"])]
