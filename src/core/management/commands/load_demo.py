from django.core.management.base import BaseCommand, CommandError

from core import demo_data
from tenancy.models import Tenant


class Command(BaseCommand):
    help = "Load a fictional, fully filled demo group into an empty database, to test the tool by hand."

    def handle(self, *args, **options):
        if Tenant.objects.exists():
            raise CommandError("The database is not empty. Use a fresh database for the demo (see the README).")
        data = demo_data.build()
        self.stdout.write(f"Loaded group '{data.group.name}' with {len(data.entities)} entities and {len(data.users)} users.")
        self.stdout.write(f"All users have the password {demo_data.PASSWORD}")
        self.stdout.write("Authenticator keys (fictional, local use only) - add them to an authenticator app:")
        for user in data.users:
            where = f" ({user['entity']})" if user["entity"] else ""
            self.stdout.write(f"  {user['email']} [{user['role']}]{where}: {user['totp_secret']}")
