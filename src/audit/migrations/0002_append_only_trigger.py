"""The database itself refuses UPDATE, DELETE and TRUNCATE on the audit log.

This holds for every database user that is not a superuser, including the application.
In hosting, the application also connects with a role that has only INSERT and SELECT on this table
(see docs/decisions.md).
"""

from django.db import migrations

FORWARD = """
CREATE OR REPLACE FUNCTION audit_log_refuse_change() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'The audit log is append-only: % is not allowed', TG_OP
        USING ERRCODE = 'insufficient_privilege';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER audit_log_no_update_delete
    BEFORE UPDATE OR DELETE ON audit_auditlogentry
    FOR EACH ROW EXECUTE FUNCTION audit_log_refuse_change();

CREATE TRIGGER audit_log_no_truncate
    BEFORE TRUNCATE ON audit_auditlogentry
    FOR EACH STATEMENT EXECUTE FUNCTION audit_log_refuse_change();
"""

BACKWARD = """
DROP TRIGGER IF EXISTS audit_log_no_truncate ON audit_auditlogentry;
DROP TRIGGER IF EXISTS audit_log_no_update_delete ON audit_auditlogentry;
DROP FUNCTION IF EXISTS audit_log_refuse_change();
"""


class Migration(migrations.Migration):
    dependencies = [("audit", "0001_initial")]
    operations = [migrations.RunSQL(FORWARD, BACKWARD)]
