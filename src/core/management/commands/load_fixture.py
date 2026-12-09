import base64

from django.core.management.base import BaseCommand, CommandError

from core.fixtures import load
from tenancy.models import Tenant


class Command(BaseCommand):
    help = "Load the fictional step 02 test fixture into an empty database."

    def handle(self, *args, **options):
        if Tenant.objects.exists():
            raise CommandError("The database is not empty. Use a fresh database for the fixture.")
        fx = load()
        self.stdout.write(f"Loaded {len(fx.tenants)} tenants, {len(fx.entities)} entities, {len(fx.users)} users.")
        self.stdout.write("All users have the password from tests/fixtures/step02.json.")
        self.stdout.write("Authenticator keys (fictional, local use only) - add them to an authenticator app:")
        for key, user in fx.users.items():
            device = user.totpdevice_set.first()
            secret = base64.b32encode(device.bin_key).decode("ascii").rstrip("=")
            self.stdout.write(f"  {user.email}: {secret}")
