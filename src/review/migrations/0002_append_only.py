"""Comments, replies, status changes and approval signatures are written once. The database refuses update and delete."""

from django.db import migrations

TABLES = ["review_reviewcomment", "review_commentreply", "review_commentstatuschange", "review_approvalsignature"]

FORWARD = """
CREATE OR REPLACE FUNCTION review_refuse_change() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'Review records cannot be changed or deleted' USING ERRCODE = 'insufficient_privilege';
END;
$$ LANGUAGE plpgsql;
""" + "".join(
    f"CREATE TRIGGER {t}_append_only BEFORE UPDATE OR DELETE ON {t} FOR EACH ROW EXECUTE FUNCTION review_refuse_change();\n"
    for t in TABLES
)

BACKWARD = "".join(f"DROP TRIGGER IF EXISTS {t}_append_only ON {t};\n" for t in TABLES) + "DROP FUNCTION IF EXISTS review_refuse_change();\n"


class Migration(migrations.Migration):
    dependencies = [("review", "0001_initial")]
    operations = [migrations.RunSQL(FORWARD, BACKWARD)]
