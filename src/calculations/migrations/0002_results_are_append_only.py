"""Calculation runs and results are written once. The database refuses any update or delete."""

from django.db import migrations

TABLES = ["calculations_calculationrun", "calculations_emissionresult", "calculations_energyresult"]

FORWARD = """
CREATE OR REPLACE FUNCTION calculations_refuse_change() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'Calculation results cannot be changed or deleted' USING ERRCODE = 'insufficient_privilege';
END;
$$ LANGUAGE plpgsql;
""" + "".join(
    f"CREATE TRIGGER {t}_append_only BEFORE UPDATE OR DELETE ON {t} FOR EACH ROW EXECUTE FUNCTION calculations_refuse_change();\n"
    for t in TABLES
)

BACKWARD = "".join(f"DROP TRIGGER IF EXISTS {t}_append_only ON {t};\n" for t in TABLES) + "DROP FUNCTION IF EXISTS calculations_refuse_change();\n"


class Migration(migrations.Migration):
    dependencies = [("calculations", "0001_initial")]
    operations = [migrations.RunSQL(FORWARD, BACKWARD)]
