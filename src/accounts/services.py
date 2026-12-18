import secrets
import string

from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django_otp.plugins.otp_static.models import StaticDevice, StaticToken
from django_otp.plugins.otp_totp.models import TOTPDevice

from access.policy import Action, require
from audit.models import AuditAction
from audit.services import record

from .models import Role, RoleAssignment, User

RECOVERY_CODE_COUNT = 10

# SPEC 8 (14 Dec 2026): every user logs in again at the latest this long after login, also when active.
MAX_SESSION_HOURS = 8
LOGIN_AT_SESSION_KEY = "login_at"


def generate_temporary_password() -> str:
    alphabet = string.ascii_letters + string.digits
    while True:
        candidate = "".join(secrets.choice(alphabet) for _ in range(16))
        if any(c.islower() for c in candidate) and any(c.isupper() for c in candidate) and any(c.isdigit() for c in candidate):
            return candidate


@transaction.atomic
def create_user(actor, group, email, full_name):
    """The group admin creates a user. Returns (user, temporary_password). The password is shown once."""
    require(actor, Action.MANAGE_USERS, group)
    temporary_password = generate_temporary_password()
    user = User.objects.create_user(
        email=email, tenant=group.tenant, full_name=full_name, password=temporary_password, must_change_password=True
    )
    record(AuditAction.CREATE, actor=actor, obj=user, new={"email": user.email, "full_name": user.full_name})
    return user, temporary_password


@transaction.atomic
def assign_role(actor, user, role, group, entity=None, valid_from=None, valid_until=None, unit=None):
    require(actor, Action.MANAGE_USERS, group)
    if not can_manage_roles_of(user, group):
        from access.policy import AccessDenied, deny

        raise AccessDenied(deny("access.user_other_group"))
    assignment = RoleAssignment(user=user, role=role, group=group, entity=entity, unit=unit, valid_until=valid_until)
    if valid_from:
        assignment.valid_from = valid_from
    assignment.full_clean()
    assignment.save()
    record(
        AuditAction.ROLE_ASSIGNED,
        actor=actor,
        obj=user,
        new={
            "assignment_id": assignment.id,
            "role": role,
            "group": group.id,
            "entity": entity.id if entity else None,
            "unit": unit.id if unit else None,
            "valid_from": assignment.valid_from,
            "valid_until": valid_until,
        },
    )
    return assignment


@transaction.atomic
def remove_role(actor, assignment):
    require(actor, Action.MANAGE_USERS, assignment.group)
    old = {
        "assignment_id": assignment.id,
        "role": assignment.role,
        "group": assignment.group_id,
        "entity": assignment.entity_id,
        "valid_from": assignment.valid_from,
        "valid_until": assignment.valid_until,
    }
    user = assignment.user
    assignment.delete()
    record(AuditAction.ROLE_REMOVED, actor=actor, obj=user, old=old)


@transaction.atomic
def reset_password(actor, group, user):
    require(actor, Action.MANAGE_USERS, group)
    _require_user_in_group(user, group)
    temporary_password = generate_temporary_password()
    user.set_password(temporary_password)
    user.must_change_password = True
    user.save(update_fields=["password", "must_change_password"])
    end_sessions(user)
    record(AuditAction.PASSWORD_RESET, actor=actor, obj=user)
    return temporary_password


@transaction.atomic
def reset_two_factor(actor, group, user):
    require(actor, Action.MANAGE_USERS, group)
    _require_user_in_group(user, group)
    TOTPDevice.objects.filter(user=user).delete()
    StaticDevice.objects.filter(user=user).delete()
    end_sessions(user)
    record(AuditAction.TWO_FACTOR_RESET, actor=actor, obj=user)


@transaction.atomic
def change_own_password(user, new_password):
    validate_password(new_password, user)
    user.set_password(new_password)
    user.must_change_password = False
    user.save(update_fields=["password", "must_change_password"])
    record(AuditAction.PASSWORD_CHANGED, actor=user, obj=user)


@transaction.atomic
def renew_recovery_codes(user):
    """New recovery codes for the user's own login (My settings, step 51). The old codes stop working. Returns the
    codes (shown once). Only for a user with a confirmed authenticator app."""
    if not has_confirmed_two_factor(user):
        raise ValueError("No confirmed two-step login.")
    StaticDevice.objects.filter(user=user).delete()
    static = StaticDevice.objects.create(user=user, name="Recovery codes", confirmed=True)
    codes = [StaticToken.random_token() for _ in range(RECOVERY_CODE_COUNT)]
    StaticToken.objects.bulk_create([StaticToken(device=static, token=code) for code in codes])
    record(AuditAction.UPDATE, actor=user, obj=user, new={"recovery_codes": "renewed"})
    return codes


def recovery_codes_left(user) -> int:
    return StaticToken.objects.filter(device__user=user, device__confirmed=True).count()


def unconfirmed_totp_device(user):
    device = TOTPDevice.objects.filter(user=user, confirmed=False).first()
    if device is None:
        device = TOTPDevice.objects.create(user=user, name="Authenticator app", confirmed=False)
    return device


@transaction.atomic
def confirm_totp_device(user, device):
    """Mark the device confirmed and create new recovery codes. Returns the codes (shown once)."""
    device.confirmed = True
    device.save(update_fields=["confirmed"])
    TOTPDevice.objects.filter(user=user, confirmed=False).delete()
    StaticDevice.objects.filter(user=user).delete()
    static = StaticDevice.objects.create(user=user, name="Recovery codes", confirmed=True)
    codes = [StaticToken.random_token() for _ in range(RECOVERY_CODE_COUNT)]
    StaticToken.objects.bulk_create([StaticToken(device=static, token=code) for code in codes])
    record(AuditAction.TWO_FACTOR_CONFIRMED, actor=user, obj=user)
    return codes


def device_for_code(user, code):
    """Check the code against the user's confirmed authenticator app, then against the recovery codes."""
    for device in list(TOTPDevice.objects.filter(user=user, confirmed=True)) + list(
        StaticDevice.objects.filter(user=user, confirmed=True)
    ):
        if device.verify_token(code):
            return device
    return None


def has_confirmed_two_factor(user) -> bool:
    return TOTPDevice.objects.filter(user=user, confirmed=True).exists()


def can_manage_roles_of(user, group) -> bool:
    """A group admin gives roles only to users of the own tenant who have no role yet or a role in this group (SPEC 8,
    14 Dec 2026). Roles that ended count too."""
    if user.tenant_id != group.tenant_id:
        return False
    groups = set(RoleAssignment.objects.filter(user=user).values_list("group_id", flat=True))
    return not groups or group.id in groups


def can_reset_login_of(user, group) -> bool:
    """A group admin resets the password or two-step login only of users whose roles are all in this group. A user
    with roles in more groups (for example the consultant) is reset by support; otherwise the admin of one group
    could take over the account and so enter another group (security audit F7)."""
    if user.tenant_id != group.tenant_id:
        return False
    return not RoleAssignment.objects.filter(user=user).exclude(group=group).exists()


def end_sessions(user, *, keep_key=None) -> int:
    """Delete every server session of the user (security audit S2, S3). Needed after a reset of the password or the
    two-step login. The session store has no user column, so the sessions are read and matched on the user id."""
    from django.contrib.auth import SESSION_KEY
    from django.contrib.sessions.models import Session
    from django.utils import timezone

    ended = 0
    for session in Session.objects.filter(expire_date__gt=timezone.now()).iterator():
        if session.session_key == keep_key:
            continue
        if session.get_decoded().get(SESSION_KEY) == str(user.pk):
            session.delete()
            ended += 1
    return ended


def _require_user_in_group(user, group):
    from access.policy import AccessDenied, deny

    if user.tenant_id != group.tenant_id:
        raise AccessDenied(deny("access.other_tenant"))
    if not can_reset_login_of(user, group):
        raise AccessDenied(deny("access.user_other_group"))


__all__ = ["Role"]
