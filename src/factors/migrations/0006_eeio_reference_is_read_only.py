"""Sectors, locations and exchange rates of a released library cannot change (same rule as factors, migration 0002)."""

from django.db import migrations

TABLES = ["factors_eeiosector", "factors_eeiolocation", "factors_exchangerate"]

FORWARD = "\n".join(
    f"""CREATE TRIGGER {table}_read_only
    BEFORE INSERT OR UPDATE OR DELETE ON {table}
    FOR EACH ROW EXECUTE FUNCTION factors_factor_refuse_change();"""
    for table in TABLES
)
BACKWARD = "\n".join(f"DROP TRIGGER IF EXISTS {table}_read_only ON {table};" for table in TABLES)


class Migration(migrations.Migration):
    dependencies = [("factors", "0005_eeio_reference")]
    operations = [migrations.RunSQL(FORWARD, BACKWARD)]
