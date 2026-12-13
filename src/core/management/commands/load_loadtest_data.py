import json

from django.core.management.base import BaseCommand, CommandError

from core import loadtest_data
from tenancy.models import Tenant


class Command(BaseCommand):
    help = "Load the fictional load-test group (25 entities, 79 users by default) into an empty database."

    def add_arguments(self, parser):
        parser.add_argument("--users-file", required=True, help="Where to write the users and their authenticator keys (JSON). Keep it out of git.")
        parser.add_argument("--entity-users", type=int, default=loadtest_data.ENTITY_USERS_PER_ENTITY, help="Entity users per entity (default 2).")

    def handle(self, *args, **options):
        if Tenant.objects.exists():
            raise CommandError("The database is not empty. Use a fresh database for the load test.")
        data = loadtest_data.build(options["entity_users"])
        payload = {
            "group_id": data.group.id,
            "period_id": data.period.id,
            "password": loadtest_data.PASSWORD,
            "users": data.users,
        }
        with open(options["users_file"], "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=1)
        self.stdout.write(f"Loaded {data.group.entities.count()} entities and {len(data.users)} users.")
        self.stdout.write(f"Users and fictional authenticator keys: {options['users_file']}")
