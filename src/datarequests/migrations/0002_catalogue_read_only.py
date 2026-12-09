"""A released question catalogue and its questions cannot change or be deleted (enforced in the database)."""

from django.db import migrations

FORWARD = """
CREATE OR REPLACE FUNCTION datarequests_catalogue_refuse_change() RETURNS trigger AS $$
BEGIN
    IF OLD.status = 'released' THEN
        RAISE EXCEPTION 'Question catalogue % is released and read-only', OLD.id USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER datarequests_catalogue_read_only
    BEFORE UPDATE OR DELETE ON datarequests_questioncatalogue
    FOR EACH ROW EXECUTE FUNCTION datarequests_catalogue_refuse_change();

CREATE OR REPLACE FUNCTION datarequests_question_refuse_change() RETURNS trigger AS $$
DECLARE
    cat_id bigint;
BEGIN
    IF TG_OP = 'INSERT' THEN cat_id := NEW.catalogue_id; ELSE cat_id := OLD.catalogue_id; END IF;
    IF EXISTS (SELECT 1 FROM datarequests_questioncatalogue WHERE id = cat_id AND status = 'released') THEN
        RAISE EXCEPTION 'Question catalogue % is released and read-only', cat_id USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER datarequests_question_read_only
    BEFORE INSERT OR UPDATE OR DELETE ON datarequests_question
    FOR EACH ROW EXECUTE FUNCTION datarequests_question_refuse_change();
"""

BACKWARD = """
DROP TRIGGER IF EXISTS datarequests_question_read_only ON datarequests_question;
DROP FUNCTION IF EXISTS datarequests_question_refuse_change();
DROP TRIGGER IF EXISTS datarequests_catalogue_read_only ON datarequests_questioncatalogue;
DROP FUNCTION IF EXISTS datarequests_catalogue_refuse_change();
"""


class Migration(migrations.Migration):
    dependencies = [("datarequests", "0001_initial")]
    operations = [migrations.RunSQL(FORWARD, BACKWARD)]
