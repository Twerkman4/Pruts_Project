from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from tenancy.models import ConsolidationUnit, Entity, ReportingGroup, Tenant


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, tenant, full_name, password=None, **extra):
        if not email:
            raise ValueError("Email is required")
        user = self.model(email=self.normalize_email(email).lower(), tenant=tenant, full_name=full_name, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user


class User(AbstractBaseUser):
    """A person who logs in. Rights come from RoleAssignment, never from a field on the user."""

    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT, related_name="users")
    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=200)
    is_active = models.BooleanField(default=True)
    must_change_password = models.BooleanField(default=True)
    tour_done_at = models.DateTimeField(null=True, blank=True, help_text="When the user finished or skipped the tour for new users (SPEC 8)")
    show_entities = models.BooleanField(default=False, help_text="Menu preference for group roles: list every entity in the left menu")
    number_format = models.CharField(
        max_length=5, choices=[("nl", "1.234,56"), ("en", "1,234.56")], default="nl",
        help_text="Notation of numbers on screens, in pasted values and in exports (SPEC 5.7)",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    def __str__(self):
        return self.email


class Role(models.TextChoices):
    GROUP_ADMIN = "group_admin", "Group admin"
    GROUP_REVIEWER = "group_reviewer", "Group reviewer"
    AUDITOR = "auditor", "External auditor"
    ENTITY_MANAGER = "entity_manager", "Entity manager"
    ENTITY_USER = "entity_user", "Entity user"
    SUBHOLDING_MANAGER = "subholding_manager", "Sub-holding manager"


GROUP_ROLES = {Role.GROUP_ADMIN, Role.GROUP_REVIEWER, Role.AUDITOR}
ENTITY_ROLES = {Role.ENTITY_MANAGER, Role.ENTITY_USER}
# Step 84 (SPEC 4): responsible for one sub-consolidation that is a DMA scope. Neither a group role nor an entity role.
SUBHOLDING_ROLES = {Role.SUBHOLDING_MANAGER}


class RoleAssignmentQuerySet(models.QuerySet):
    def active(self, on_date=None):
        on_date = on_date or timezone.localdate()
        return self.filter(valid_from__lte=on_date).filter(
            models.Q(valid_until__isnull=True) | models.Q(valid_until__gte=on_date)
        )


class RoleAssignment(models.Model):
    """User + role + scope. A group role has a group; an entity role has an entity."""

    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name="role_assignments")
    role = models.CharField(max_length=20, choices=Role.choices)
    group = models.ForeignKey(ReportingGroup, on_delete=models.PROTECT, related_name="role_assignments")
    entity = models.ForeignKey(Entity, null=True, blank=True, on_delete=models.PROTECT, related_name="role_assignments")
    unit = models.ForeignKey(ConsolidationUnit, null=True, blank=True, on_delete=models.PROTECT, related_name="role_assignments",
                             help_text="Only for the sub-holding manager: the DMA scope this role is for (step 84)")
    valid_from = models.DateField(default=timezone.localdate)
    valid_until = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = RoleAssignmentQuerySet.as_manager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                name="role_scope_group_entity_or_unit",
                condition=(
                    models.Q(role__in=["group_admin", "group_reviewer", "auditor"], entity__isnull=True, unit__isnull=True)
                    | models.Q(role__in=["entity_manager", "entity_user"], entity__isnull=False, unit__isnull=True)
                    | models.Q(role="subholding_manager", entity__isnull=True, unit__isnull=False)
                ),
            ),
            models.CheckConstraint(
                name="auditor_has_end_date",
                condition=~models.Q(role="auditor") | models.Q(valid_until__isnull=False),
            ),
            models.UniqueConstraint(fields=["user", "role", "group", "entity"], name="unique_role_assignment"),
            models.UniqueConstraint(fields=["user", "role", "unit"], condition=models.Q(unit__isnull=False), name="unique_unit_role_assignment"),
        ]

    def clean(self):
        if self.role in ENTITY_ROLES and self.entity_id and self.entity.group_id != self.group_id:
            raise ValidationError("The entity does not belong to this group.")
        if self.role in SUBHOLDING_ROLES:
            if not self.unit_id:
                raise ValidationError("A sub-holding manager needs a sub-consolidation.")
            if self.unit.group_id != self.group_id:
                raise ValidationError("The sub-consolidation does not belong to this group.")
            if not self.unit.is_dma_scope:
                raise ValidationError("A sub-holding manager is only possible for a sub-consolidation that is a DMA scope.")
        if self.group_id and self.user_id and self.group.tenant_id != self.user.tenant_id:
            raise ValidationError("The user and the group belong to different tenants.")
        if self.valid_until and self.valid_until < self.valid_from:
            raise ValidationError("The end date is before the start date.")

    def __str__(self):
        scope = self.entity or self.unit or self.group
        return f"{self.user} - {self.role} - {scope}"
