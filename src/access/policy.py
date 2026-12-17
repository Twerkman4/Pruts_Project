"""The one place where access rights are decided (SPEC section 4).

Every view and service asks `require(user, action, target)` or `decide(...)`. Nothing else decides rights.
Hiding a button in a screen is never the security; this module is.
"""

from contextvars import ContextVar
from dataclasses import dataclass
from enum import StrEnum

from django.core.exceptions import PermissionDenied

from accounts.models import ENTITY_ROLES, GROUP_ROLES, SUBHOLDING_ROLES, Role, RoleAssignment
from tenancy.models import ConsolidationUnit, Entity, PeriodStatus, ReportingGroup, ReportingPeriod


class Action(StrEnum):
    VIEW_GROUP = "view_group"
    VIEW_UNIT = "view_unit"  # step 84: the overview of one sub-consolidation (target: the unit)
    VIEW_ENTITY_DATA = "view_entity_data"
    EDIT_ENTITY_DATA = "edit_entity_data"
    SUBMIT_ENTITY = "submit_entity"
    REOPEN_ENTITY = "reopen_entity"
    MANAGE_ENTITIES = "manage_entities"
    MANAGE_USERS = "manage_users"
    MANAGE_PERIODS = "manage_periods"
    VIEW_AUDIT_LOG = "view_audit_log"
    VIEW_DMA = "view_dma"
    EDIT_DMA = "edit_dma"
    APPROVE_DMA = "approve_dma"
    REOPEN_DMA = "reopen_dma"
    MANAGE_DATA_REQUEST = "manage_data_request"
    RUN_CALCULATION = "run_calculation"
    MANAGE_SCOPE3 = "manage_scope3"
    EDIT_SCOPE3 = "edit_scope3"
    SUBMIT_SCOPE3 = "submit_scope3"
    REOPEN_SCOPE3 = "reopen_scope3"
    COMMENT = "comment"
    CLOSE_COMMENT = "close_comment"
    REPLY_COMMENT = "reply_comment"
    MARK_REVIEWED = "mark_reviewed"
    APPROVE_PERIOD = "approve_period"
    WITHDRAW_APPROVAL = "withdraw_approval"
    VIEW_DISCLOSURE = "view_disclosure"
    EDIT_DISCLOSURE = "edit_disclosure"
    APPROVE_DISCLOSURE = "approve_disclosure"
    REOPEN_DISCLOSURE = "reopen_disclosure"
    MANAGE_PHASE_IN = "manage_phase_in"
    MANAGE_GROUP_SETTINGS = "manage_group_settings"


GROUP_LEVEL_ACTIONS = {
    Action.VIEW_GROUP,
    Action.MANAGE_ENTITIES,
    Action.MANAGE_USERS,
    Action.MANAGE_PERIODS,
    Action.VIEW_AUDIT_LOG,
    Action.VIEW_DMA,
    Action.EDIT_DMA,
    Action.APPROVE_DMA,
    Action.REOPEN_DMA,
    Action.MANAGE_DATA_REQUEST,
    Action.RUN_CALCULATION,
    Action.MANAGE_SCOPE3,
    Action.APPROVE_PERIOD,
    Action.WITHDRAW_APPROVAL,
    Action.VIEW_DISCLOSURE,
    Action.EDIT_DISCLOSURE,
    Action.APPROVE_DISCLOSURE,
    Action.REOPEN_DISCLOSURE,
    Action.MANAGE_PHASE_IN,
    Action.MANAGE_GROUP_SETTINGS,
}
DISCLOSURE_ACTIONS = {Action.VIEW_DISCLOSURE, Action.EDIT_DISCLOSURE, Action.APPROVE_DISCLOSURE, Action.REOPEN_DISCLOSURE}
DMA_ACTIONS = {Action.VIEW_DMA, Action.EDIT_DMA, Action.APPROVE_DMA, Action.REOPEN_DMA}
ENTITY_LEVEL_ACTIONS = {
    Action.VIEW_ENTITY_DATA,
    Action.EDIT_ENTITY_DATA,
    Action.SUBMIT_ENTITY,
    Action.REOPEN_ENTITY,
    Action.EDIT_SCOPE3,
    Action.SUBMIT_SCOPE3,
    Action.REOPEN_SCOPE3,
    Action.COMMENT,
    Action.CLOSE_COMMENT,
    Action.REPLY_COMMENT,
    Action.MARK_REVIEWED,
}
SCOPE3_ACTIONS = {Action.EDIT_SCOPE3, Action.SUBMIT_SCOPE3, Action.REOPEN_SCOPE3}


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str  # a key in the language file, shown to the user when refused

    def __bool__(self):
        return self.allowed


ALLOW = Decision(True, "access.allowed")


def deny(reason):
    return Decision(False, reason)


class AccessDenied(PermissionDenied):
    def __init__(self, decision: Decision):
        super().__init__(decision.reason)
        self.decision = decision


def active_roles(user, group: ReportingGroup):
    """Role assignments of the user in this group that are valid today."""
    return list(RoleAssignment.objects.active().filter(user=user, group=group))


def entered_for_entity_note(user, entity: Entity) -> str:
    """Step 53 (SPEC 4): the reason text of an audit entry when a group admin, or since step 84b a sub-holding manager,
    changes entity data without being one of the entity's own people. Empty for the entity's own people."""
    from core.texts import t

    roles = list(RoleAssignment.objects.active().filter(user=user, group=entity.group))
    if any(a.entity_id == entity.id and a.role in ENTITY_ROLES for a in roles):
        return ""
    if any(a.role == Role.GROUP_ADMIN for a in roles):
        return t("audit.entered_by_group_admin")
    return t("audit.entered_by_subholding_manager")  # step 84b: the only other role that may fill in


# The period the user chose in the top bar, per group, for the current request (SPEC 8: one context for all
# modules). Set by core.middleware.ContextMiddleware from the session; empty outside a request.
_selected_periods: ContextVar[dict] = ContextVar("selected_periods", default={})


def select_periods(choices: dict):
    """Use these period choices ({group id: period id}) in the current request. Returns a token for reset."""
    return _selected_periods.set(dict(choices))


def reset_periods(token):
    _selected_periods.reset(token)


def selectable_periods(group: ReportingGroup):
    """Periods a user can switch to: open and closed ones, newest first. Draft periods are not shown."""
    return group.periods.exclude(status=PeriodStatus.DRAFT).order_by("-start_date")


def current_period(group: ReportingGroup):
    """The period of the top bar: the one the user chose for this group, else the newest open period. A closed
    period can be chosen to read; the rules below refuse every change in it."""
    chosen = _selected_periods.get().get(str(group.id))
    if chosen:
        period = selectable_periods(group).filter(pk=chosen).first()
        if period is not None:
            return period
    return group.periods.filter(status=PeriodStatus.OPEN).order_by("-start_date").first()


def is_locked(entity: Entity, period: ReportingPeriod, theme: str | None = None) -> bool:
    """With a theme: that theme is submitted (the profile: any theme is). Without: every theme of the entity is
    submitted, so the entity is 'Submitted' (step 32, SPEC 5.3)."""
    from submissions.services import is_fully_submitted, is_theme_locked

    return is_fully_submitted(entity, period) if theme is None else is_theme_locked(entity, period, theme)


def is_scope3_locked(entity: Entity, period: ReportingPeriod) -> bool:
    """Scope 3 amounts have their own submission and lock (SPEC 6.3)."""
    from scope3.models import Scope3Submission, SubmissionStatus

    return Scope3Submission.objects.filter(entity=entity, period=period, status=SubmissionStatus.SUBMITTED).exists()


def is_period_approved(period: ReportingPeriod) -> bool:
    """True while the period's figures are approved (SPEC 5.4). Then nothing can be reopened."""
    from review.models import ApprovalStatus, PeriodApproval

    return PeriodApproval.objects.filter(period=period, status=ApprovalStatus.APPROVED).exists()


def any_period_approved(group: ReportingGroup) -> bool:
    """True once any period of the group has approved figures (SPEC 8, step 40): then the group settings are fixed."""
    from review.models import ApprovalStatus, PeriodApproval

    return PeriodApproval.objects.filter(period__group=group, status=ApprovalStatus.APPROVED).exists()


def _resolve(target):
    """The group, entity and sub-consolidation of a target. A unit is a target for its overview and its DMA (step 84)."""
    if isinstance(target, Entity):
        return target.group, target, None
    if isinstance(target, ReportingGroup):
        return target, None, None
    if isinstance(target, ConsolidationUnit):
        return target.group, None, target
    raise TypeError(f"Unsupported target for access decision: {type(target).__name__}")


def decide(user, action: Action, target, period: ReportingPeriod | None = None, *, topic: str = "E1",
           theme: str | None = None) -> Decision:
    """topic: only for disclosure actions, the topic whose group disclosures are meant (E1 to E5; step 22).
    theme: only for entity data, the theme whose answers are changed, submitted or reopened (step 32). Without a theme,
    a change counts as a change of the profile: it is locked while any theme is submitted."""
    if user is None or not getattr(user, "is_authenticated", False) or not user.is_active:
        return deny("access.not_logged_in")

    group, entity, unit = _resolve(target)

    if not user.tenant.is_active:
        return deny("access.tenant_blocked")

    if group.tenant_id != user.tenant_id:
        return deny("access.other_tenant")

    if action in ENTITY_LEVEL_ACTIONS and entity is None:
        raise TypeError(f"Action {action} needs an entity as target.")

    if period is not None and period.group_id != group.id:
        return deny("access.period_other_group")

    roles = active_roles(user, group)
    group_roles = {a.role for a in roles if a.role in GROUP_ROLES}
    entity_roles = {a.role for a in roles if a.role in ENTITY_ROLES and entity is not None and a.entity_id == entity.id}

    managed = {a.unit_id for a in roles if a.role in SUBHOLDING_ROLES}  # step 84: the DMA scopes this user manages

    if not roles:
        return deny("access.no_role_in_group")

    # Sub-consolidation as target (step 84): its overview and its own DMA.
    if unit is not None:
        if action == Action.VIEW_UNIT:
            return ALLOW if group_roles or manages_unit(managed, unit) else deny("access.other_unit")
        if action in DMA_ACTIONS:
            return _decide_unit_dma(action, unit, group_roles, managed, period)
        raise TypeError(f"Action {action} does not take a sub-consolidation as target.")
    if action == Action.VIEW_UNIT:
        raise TypeError("VIEW_UNIT needs a sub-consolidation as target.")
    if entity is not None and action in DMA_ACTIONS:  # step 84b: the DMA of an entity with its own DMA
        return _decide_entity_dma(action, entity, group_roles, entity_roles, managed, period)

    # Group-level actions.
    if action == Action.VIEW_GROUP:
        return ALLOW if group_roles else deny("access.group_role_required")
    if action in {Action.MANAGE_ENTITIES, Action.MANAGE_USERS, Action.MANAGE_PERIODS, Action.MANAGE_DATA_REQUEST, Action.RUN_CALCULATION,
                  Action.MANAGE_SCOPE3, Action.APPROVE_PERIOD, Action.WITHDRAW_APPROVAL, Action.MANAGE_PHASE_IN}:
        return ALLOW if Role.GROUP_ADMIN in group_roles else deny("access.group_admin_required")
    if action == Action.MANAGE_GROUP_SETTINGS:  # SPEC 8, step 40: only until the first approved period
        if Role.GROUP_ADMIN not in group_roles:
            return deny("access.group_admin_required")
        return deny("access.group_settings_locked") if any_period_approved(group) else ALLOW
    if action == Action.VIEW_AUDIT_LOG:
        return ALLOW if group_roles & {Role.GROUP_ADMIN, Role.AUDITOR} else deny("access.audit_log_not_allowed")
    if action in DMA_ACTIONS:
        return _decide_dma(action, group, group_roles, period)
    if action in DISCLOSURE_ACTIONS:
        return _decide_disclosure(action, group_roles, period, topic)

    # Entity-level actions.
    manager = manages_entity(managed, entity)  # step 84: the sub-holding manager of this entity's DMA scope
    if action == Action.VIEW_ENTITY_DATA:
        return ALLOW if (group_roles or entity_roles or manager) else deny("access.other_entity")

    if action in {Action.COMMENT, Action.CLOSE_COMMENT, Action.REPLY_COMMENT, Action.MARK_REVIEWED}:
        return _decide_review(action, group, entity, group_roles, entity_roles, period, manager)

    if action in SCOPE3_ACTIONS:
        locked = is_scope3_locked
    else:
        from submissions.services import PROFILE, is_theme_locked

        def locked(entity, period):
            return is_theme_locked(entity, period, theme or PROFILE)

    if action in {Action.REOPEN_ENTITY, Action.REOPEN_SCOPE3}:
        if Role.GROUP_ADMIN not in group_roles:
            return deny("access.group_admin_required")
        period = period or current_period(group)
        if period is None or not locked(entity, period):
            return deny("access.not_submitted")
        if is_period_approved(period):
            return deny("access.period_approved")
        return ALLOW

    # EDIT and SUBMIT (energy questions or scope 3 amounts): people of this entity, only while the period is open and
    # not locked. Step 53: the group admin may also fill in (not submit) under the same lock (SPEC 4).
    # Step 84b: the sub-holding manager may fill in for the entities under the own sub-consolidation too, never submit.
    admin_fills_in = (Role.GROUP_ADMIN in group_roles or manager) and action in {Action.EDIT_ENTITY_DATA, Action.EDIT_SCOPE3}
    if not entity_roles and not admin_fills_in:
        if group_roles & {Role.GROUP_REVIEWER, Role.AUDITOR} and not group_roles & {Role.GROUP_ADMIN}:
            return deny("access.read_only_role")
        if manager:  # step 84b: the sub-holding manager fills in, but never submits
            return deny("access.entity_manager_required")
        return deny("access.other_entity")
    if not entity.is_active:
        return deny("access.entity_inactive")
    period = period or current_period(group)
    if period is None or period.status != PeriodStatus.OPEN:
        return deny("access.period_not_open")
    if locked(entity, period):
        return deny("access.locked")
    if action in {Action.EDIT_ENTITY_DATA, Action.EDIT_SCOPE3}:
        return ALLOW
    if action in {Action.SUBMIT_ENTITY, Action.SUBMIT_SCOPE3}:
        return ALLOW if Role.ENTITY_MANAGER in entity_roles else deny("access.entity_manager_required")

    raise ValueError(f"Unknown action {action}")


def _decide_review(action, group, entity, group_roles, entity_roles, period, manager=False):
    """Review rules (SPEC 5.4): reviewer and admin comment and close; the entity's own people and the group reviewer
    and admin reply; only the admin marks an entity as reviewed. The auditor only reads. Step 84: the sub-holding
    manager comments, closes and replies on the entities of the own DMA scope, like a reviewer."""
    period = period or current_period(group)
    if period is None or period.status == PeriodStatus.CLOSED:
        return deny("access.period_not_open")
    reviewers = group_roles & {Role.GROUP_ADMIN, Role.GROUP_REVIEWER} or ({Role.SUBHOLDING_MANAGER} if manager else set())
    if action in {Action.COMMENT, Action.CLOSE_COMMENT}:
        if reviewers:
            return ALLOW
        return deny("access.read_only_role") if group_roles else deny("access.reviewer_required")
    if action == Action.REPLY_COMMENT:
        if reviewers or entity_roles:
            return ALLOW
        return deny("access.read_only_role") if group_roles else deny("access.other_entity")
    if action == Action.MARK_REVIEWED:
        if Role.GROUP_ADMIN not in group_roles:
            return deny("access.group_admin_required")
        if is_period_approved(period):
            return deny("access.period_approved")
        return ALLOW
    raise ValueError(f"Unknown review action {action}")


def _decide_dma(action, group, group_roles, period):
    """DMA rules (SPEC 5.2): the group admin edits, approves and reopens; group roles read; entity roles nothing."""
    if not group_roles:
        return deny("access.dma_group_role_required")
    if action == Action.VIEW_DMA:
        return ALLOW
    if Role.GROUP_ADMIN not in group_roles:
        return deny("access.read_only_role") if group_roles else deny("access.group_admin_required")
    if period is None:
        return deny("access.dma_no_period")
    if period.status == PeriodStatus.CLOSED:
        return deny("access.dma_period_closed")
    from materiality.models import AssessmentStatus, MaterialityAssessment

    status = MaterialityAssessment.objects.filter(period=period, unit__isnull=True, entity__isnull=True).values_list("status", flat=True).first()
    approved = status == AssessmentStatus.APPROVED
    if action in {Action.EDIT_DMA, Action.APPROVE_DMA}:
        return deny("access.dma_approved") if approved else ALLOW
    if action == Action.REOPEN_DMA:
        return ALLOW if approved else deny("access.dma_not_approved")
    raise ValueError(f"Unknown DMA action {action}")


def manages_unit(managed, unit) -> bool:
    """True when the user manages this sub-consolidation or one above it (step 84)."""
    return bool(managed) and any(u.pk in managed for u in unit.ancestors_and_self())


def manages_entity(managed, entity) -> bool:
    """True when the user manages the DMA scope of this entity (step 84). A DMA scope never sits in another one
    (step 82), so any managed unit above the entity is its DMA scope."""
    return bool(managed) and any(u.pk in managed for u in entity.units())


def _decide_entity_dma(action, entity, group_roles, entity_roles, managed, period):
    """The DMA of an entity with its own DMA (step 84b, SPEC 4 and 5.2): the group admin and the entity manager of that
    entity fill it in and approve it; only the group admin reopens it. Group roles and the sub-holding manager above
    the entity read it. Other entity roles nothing."""
    if not entity.own_dma:
        return deny("access.dma_not_own")
    is_entity_manager = Role.ENTITY_MANAGER in entity_roles
    if not group_roles and not is_entity_manager and not manages_entity(managed, entity):
        return deny("access.other_entity")
    if action == Action.VIEW_DMA:
        return ALLOW
    admin = Role.GROUP_ADMIN in group_roles
    if action == Action.REOPEN_DMA and not admin:
        return deny("access.group_admin_required")
    if not admin and not is_entity_manager:
        return deny("access.read_only_role")
    return _dma_period_state(action, period, entity.group_id, entity=entity)


def _dma_period_state(action, period, group_id, **owner):
    """The period and lock checks of a DMA of one node (a sub-consolidation or an entity)."""
    if period is None:
        return deny("access.dma_no_period")
    if period.group_id != group_id:
        return deny("access.period_other_group")
    if period.status == PeriodStatus.CLOSED:
        return deny("access.dma_period_closed")
    from materiality.models import AssessmentStatus, MaterialityAssessment

    # owner = the unit or the entity whose DMA this is
    status = MaterialityAssessment.objects.filter(period=period, **owner).values_list("status", flat=True).first()
    approved = status == AssessmentStatus.APPROVED
    if action in {Action.EDIT_DMA, Action.APPROVE_DMA}:
        return deny("access.dma_approved") if approved else ALLOW
    if action == Action.REOPEN_DMA:
        return ALLOW if approved else deny("access.dma_not_approved")
    raise ValueError(f"Unknown DMA action {action}")


def _decide_unit_dma(action, unit, group_roles, managed, period):
    """The DMA of one sub-consolidation (step 84, SPEC 4 and 5.2): the group admin and the sub-holding manager of this
    DMA scope fill it in and approve it; only the group admin reopens it. Group roles read it. Entity roles nothing."""
    if not unit.is_dma_scope:
        return deny("access.dma_not_a_scope")
    above = manages_unit(managed, unit)  # the manager of this DMA scope or of one around it
    if not group_roles and not above:
        return deny("access.other_unit")
    if action == Action.VIEW_DMA:
        return ALLOW
    admin = Role.GROUP_ADMIN in group_roles
    if action == Action.REOPEN_DMA and not admin:
        return deny("access.group_admin_required")
    if not admin and unit.pk not in managed:  # step 85b: a DMA scope inside another is filled in by its own manager only
        return deny("access.read_only_role")
    return _dma_period_state(action, period, unit.group_id, unit=unit)


def _decide_disclosure(action, group_roles, period, topic="E1"):
    """Group disclosures per topic (SPEC 5.5; per topic since step 22): the group admin edits, approves and reopens; group roles read; entity roles nothing."""
    if not group_roles:
        return deny("access.group_role_required")
    if action == Action.VIEW_DISCLOSURE:
        return ALLOW
    if Role.GROUP_ADMIN not in group_roles:
        return deny("access.read_only_role")
    if period is None:
        return deny("access.dma_no_period")
    if period.status == PeriodStatus.CLOSED:
        return deny("access.period_not_open")
    from disclosures.models import DisclosureSection, SectionStatus

    status = DisclosureSection.objects.filter(period=period, topic_code=topic).values_list("status", flat=True).first()
    approved = status == SectionStatus.APPROVED
    if action in {Action.EDIT_DISCLOSURE, Action.APPROVE_DISCLOSURE}:
        return deny("access.disclosure_approved") if approved else ALLOW
    if action == Action.REOPEN_DISCLOSURE:
        return ALLOW if approved else deny("access.disclosure_not_approved")
    raise ValueError(f"Unknown disclosure action {action}")


def require(user, action: Action, target, period: ReportingPeriod | None = None, *, topic: str = "E1",
            theme: str | None = None) -> Decision:
    decision = decide(user, action, target, period, topic=topic, theme=theme)
    if not decision.allowed:
        from audit.models import AuditAction
        from audit.services import record

        if getattr(user, "is_authenticated", False):
            new = {"action": str(action), "reason": decision.reason}
            if decision.reason == "access.other_tenant":
                # The entry goes to the log of the user's own tenant: keep only type and id of the other tenant's
                # object, never its name (security audit F2).
                new.update(object_type=target._meta.label, object_id=str(target.pk))
                target = None
            record(AuditAction.ACCESS_DENIED, actor=user, obj=target, new=new)
        raise AccessDenied(decision)
    return decision


def groups_for(user):
    """Groups where the user has any valid role."""
    ids = RoleAssignment.objects.active().filter(user=user).values_list("group_id", flat=True)
    return ReportingGroup.objects.filter(id__in=ids, tenant=user.tenant).order_by("name")


def entities_visible_to(user, group: ReportingGroup):
    """Entities the user may view in this group: all of them for group roles, else only their own."""
    roles = active_roles(user, group)
    if group.tenant_id != user.tenant_id or not roles:
        return Entity.objects.none()
    if any(a.role in GROUP_ROLES for a in roles):
        return group.entities.order_by("name")
    own = {a.entity_id for a in roles if a.role in ENTITY_ROLES}
    managed = {a.unit_id for a in roles if a.role in SUBHOLDING_ROLES}
    if managed:  # step 84: the entities in the DMA scopes the user manages, at any depth
        from tenancy.structure import entity_ids_in_units

        own |= entity_ids_in_units(group, managed)
    return group.entities.filter(id__in=own).order_by("name")
