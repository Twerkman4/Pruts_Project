"""A released topic catalogue, its topics and its sub-topics cannot change or be deleted (enforced in the database)."""

from django.db import migrations

FORWARD = """
CREATE OR REPLACE FUNCTION materiality_catalogue_refuse_change() RETURNS trigger AS $$
BEGIN
    IF OLD.status = 'released' THEN
        RAISE EXCEPTION 'Topic catalogue % is released and read-only', OLD.id USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER materiality_catalogue_read_only
    BEFORE UPDATE OR DELETE ON materiality_topiccatalogue
    FOR EACH ROW EXECUTE FUNCTION materiality_catalogue_refuse_change();

CREATE OR REPLACE FUNCTION materiality_topic_refuse_change() RETURNS trigger AS $$
DECLARE
    cat_id bigint;
BEGIN
    IF TG_OP = 'INSERT' THEN cat_id := NEW.catalogue_id; ELSE cat_id := OLD.catalogue_id; END IF;
    IF EXISTS (SELECT 1 FROM materiality_topiccatalogue WHERE id = cat_id AND status = 'released') THEN
        RAISE EXCEPTION 'Topic catalogue % is released and read-only', cat_id USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER materiality_topic_read_only
    BEFORE INSERT OR UPDATE OR DELETE ON materiality_topic
    FOR EACH ROW EXECUTE FUNCTION materiality_topic_refuse_change();

CREATE OR REPLACE FUNCTION materiality_subtopic_refuse_change() RETURNS trigger AS $$
DECLARE
    t_id bigint;
BEGIN
    IF TG_OP = 'INSERT' THEN t_id := NEW.topic_id; ELSE t_id := OLD.topic_id; END IF;
    IF EXISTS (
        SELECT 1 FROM materiality_topic t JOIN materiality_topiccatalogue c ON c.id = t.catalogue_id
        WHERE t.id = t_id AND c.status = 'released'
    ) THEN
        RAISE EXCEPTION 'Topic catalogue is released and read-only' USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER materiality_subtopic_read_only
    BEFORE INSERT OR UPDATE OR DELETE ON materiality_subtopic
    FOR EACH ROW EXECUTE FUNCTION materiality_subtopic_refuse_change();
"""

BACKWARD = """
DROP TRIGGER IF EXISTS materiality_subtopic_read_only ON materiality_subtopic;
DROP FUNCTION IF EXISTS materiality_subtopic_refuse_change();
DROP TRIGGER IF EXISTS materiality_topic_read_only ON materiality_topic;
DROP FUNCTION IF EXISTS materiality_topic_refuse_change();
DROP TRIGGER IF EXISTS materiality_catalogue_read_only ON materiality_topiccatalogue;
DROP FUNCTION IF EXISTS materiality_catalogue_refuse_change();
"""


class Migration(migrations.Migration):
    dependencies = [("materiality", "0001_initial")]
    operations = [migrations.RunSQL(FORWARD, BACKWARD)]
