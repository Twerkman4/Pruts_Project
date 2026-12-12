"""The audit log is append-only, every listed action creates an entry, and tampering is detected."""

import pytest
from django.db import DatabaseError, connection, transaction
from django.urls import reverse

from accounts import services as account_services
from audit.models import AuditAction, AuditLogEntry
from audit.services import record, verify_chain
from datarequests.services import add_site, update_site
from submissions.services import reopen_entity, submit_entity
from tenancy import services as tenancy_services


def actions():
    return list(AuditLogEntry.objects.values_list("action", flat=True))


def test_update_is_refused_by_database(fx):
    entry = record(AuditAction.CREATE, actor=fx.users["admin"])
    entry.reason = "changed"
    with pytest.raises(DatabaseError), transaction.atomic():
        entry.save()


def test_delete_is_refused_by_database(fx):
    entry = record(AuditAction.CREATE, actor=fx.users["admin"])
    with pytest.raises(DatabaseError), transaction.atomic():
        entry.delete()


def test_bulk_update_and_raw_sql_refused(fx):
    record(AuditAction.CREATE, actor=fx.users["admin"])
    with pytest.raises(DatabaseError), transaction.atomic():
        AuditLogEntry.objects.update(reason="x")
    with pytest.raises(DatabaseError), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM audit_auditlogentry")
    with pytest.raises(DatabaseError), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("TRUNCATE audit_auditlogentry")


def test_chain_is_valid_and_detects_tampering(fx):
    for i in range(5):
        record(AuditAction.UPDATE, actor=fx.users["admin"], new={"i": i})
    assert verify_chain().ok
    target = AuditLogEntry.objects.order_by("id")[2]
    # Simulate someone with owner rights who switches the trigger off. The hash chain still shows it.
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cursor.execute("ALTER TABLE audit_auditlogentry DISABLE TRIGGER audit_log_no_update_delete")
        cursor.execute("UPDATE audit_auditlogentry SET new_value = '{\"i\": 99}' WHERE id = %s", [target.id])
        cursor.execute("ALTER TABLE audit_auditlogentry ENABLE TRIGGER audit_log_no_update_delete")
    check = verify_chain()
    assert not check.ok and check.first_broken_id == target.id


def test_chain_detects_removed_entry(fx):
    for i in range(4):
        record(AuditAction.UPDATE, actor=fx.users["admin"], new={"i": i})
    target = AuditLogEntry.objects.order_by("id")[1]
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cursor.execute("ALTER TABLE audit_auditlogentry DISABLE TRIGGER audit_log_no_update_delete")
        cursor.execute("DELETE FROM audit_auditlogentry WHERE id = %s", [target.id])
        cursor.execute("ALTER TABLE audit_auditlogentry ENABLE TRIGGER audit_log_no_update_delete")
    assert not verify_chain().ok


def test_every_listed_action_creates_an_entry(fx, client_for):
    admin, group = fx.users["admin"], fx.groups["northwind"]
    before = AuditLogEntry.objects.count()

    entity = tenancy_services.create_entity(admin, group, name="Northwind Castings", country="NL", local_currency="EUR")
    tenancy_services.update_entity(admin, entity, name="Northwind Castings B.V.")
    period = tenancy_services.create_period(
        admin, group, name="FY2027", start_date="2027-01-01", end_date="2027-12-31", esrs_version="2026/1563"
    )
    user, _ = account_services.create_user(admin, group, "new.person@northwind.example", "New Person")
    assignment = account_services.assign_role(admin, user, "entity_user", group, entity=entity)
    account_services.remove_role(admin, assignment)
    account_services.reset_password(admin, group, user)
    account_services.reset_two_factor(admin, group, user)
    site = add_site(fx.users["user_a"], fx.entities["A"], "Plant A1", "production", "NL")
    update_site(fx.users["user_a"], site, name="Plant A1 North")
    submit_entity(fx.users["manager_a"], fx.entities["A"], "E1")
    reopen_entity(admin, fx.entities["A"], "E1", "Correction")
    tenancy_services.set_period_status(admin, period, "closed")

    logged = actions()[before:]
    for expected in [
        AuditAction.CREATE,
        AuditAction.UPDATE,
        AuditAction.ROLE_ASSIGNED,
        AuditAction.ROLE_REMOVED,
        AuditAction.PASSWORD_RESET,
        AuditAction.TWO_FACTOR_RESET,
        AuditAction.SUBMIT,
        AuditAction.REOPEN,
    ]:
        assert expected in logged, expected
    assert len(logged) == 13
    entity_update = AuditLogEntry.objects.filter(action=AuditAction.UPDATE, object_type="tenancy.Entity").get()
    assert entity_update.old_value["name"] == "Northwind Castings"
    assert entity_update.new_value["name"] == "Northwind Castings B.V."
    assert entity_update.actor == admin


def test_login_logout_and_failed_login_are_logged(fx, client):
    client.post(reverse("accounts:login"), {"email": "admin@northwind.example", "password": "wrong"})
    failed = AuditLogEntry.objects.filter(action=AuditAction.LOGIN_FAILED).get()
    assert failed.new_value == {"email": "admin@northwind.example"}
    assert "wrong" not in str(failed.new_value)
    client.post(reverse("accounts:login"), {"email": "admin@northwind.example", "password": fx.password})
    assert AuditLogEntry.objects.filter(action=AuditAction.LOGIN, actor=fx.users["admin"]).exists()
    client.post(reverse("accounts:logout"))
    assert AuditLogEntry.objects.filter(action=AuditAction.LOGOUT, actor=fx.users["admin"]).exists()


def test_refused_access_is_logged(fx, client_for):
    client_for(fx.users["user_a"]).get(reverse("submissions:entity_detail", args=[fx.entities["B"].id]))
    entry = AuditLogEntry.objects.filter(action=AuditAction.ACCESS_DENIED).get()
    assert entry.actor == fx.users["user_a"]


def test_entity_users_cannot_view_log_but_admin_and_auditor_can(fx, client_for):
    url = reverse("audit:audit_log", args=[fx.groups["northwind"].id])
    assert client_for(fx.users["admin"]).get(url).status_code == 200
    assert client_for(fx.users["auditor"]).get(url).status_code == 200
    assert client_for(fx.users["user_a"]).get(url).status_code == 403


def test_log_viewer_shows_only_own_tenant(fx, client_for):
    record(AuditAction.CREATE, actor=fx.users["other_admin"], new={"secret": "other-tenant-marker"})
    response = client_for(fx.users["admin"]).get(reverse("audit:audit_log", args=[fx.groups["northwind"].id]))
    assert "other-tenant-marker" not in response.content.decode()
