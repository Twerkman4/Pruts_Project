"""A released factor library version, and its factors, cannot change or be deleted (enforced in the database)."""

from django.db import migrations

FORWARD = """
CREATE OR REPLACE FUNCTION factors_library_refuse_change() RETURNS trigger AS $$
BEGIN
    IF OLD.status = 'released' THEN
        RAISE EXCEPTION 'Factor library version % is released and read-only', OLD.id
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER factors_library_read_only
    BEFORE UPDATE OR DELETE ON factors_factorlibraryversion
    FOR EACH ROW EXECUTE FUNCTION factors_library_refuse_change();

CREATE OR REPLACE FUNCTION factors_factor_refuse_change() RETURNS trigger AS $$
DECLARE
    lib_id bigint;
BEGIN
    IF TG_OP = 'INSERT' THEN lib_id := NEW.library_version_id; ELSE lib_id := OLD.library_version_id; END IF;
    IF EXISTS (SELECT 1 FROM factors_factorlibraryversion WHERE id = lib_id AND status = 'released') THEN
        RAISE EXCEPTION 'Factor library version % is released and read-only', lib_id
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF TG_OP = 'UPDATE' AND NEW.library_version_id <> OLD.library_version_id
       AND EXISTS (SELECT 1 FROM factors_factorlibraryversion WHERE id = NEW.library_version_id AND status = 'released') THEN
        RAISE EXCEPTION 'Factor library version % is released and read-only', NEW.library_version_id
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER factors_factor_read_only
    BEFORE INSERT OR UPDATE OR DELETE ON factors_emissionfactor
    FOR EACH ROW EXECUTE FUNCTION factors_factor_refuse_change();
"""

BACKWARD = """
DROP TRIGGER IF EXISTS factors_factor_read_only ON factors_emissionfactor;
DROP FUNCTION IF EXISTS factors_factor_refuse_change();
DROP TRIGGER IF EXISTS factors_library_read_only ON factors_factorlibraryversion;
DROP FUNCTION IF EXISTS factors_library_refuse_change();
"""


class Migration(migrations.Migration):
    dependencies = [("factors", "0001_initial")]
    operations = [migrations.RunSQL(FORWARD, BACKWARD)]
