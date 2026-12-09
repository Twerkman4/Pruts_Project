"""Loads the fictional test fixture (tests/fixtures/step02.json). Used by tests and by `manage.py load_fixture`."""

import json
from dataclasses import dataclass, field
from datetime import date

from django.conf import settings
from django.db import transaction
from django_otp.plugins.otp_totp.models import TOTPDevice

from accounts.models import RoleAssignment, User
from tenancy.models import Entity, ReportingGroup, ReportingPeriod, Tenant


@dataclass
class Fixture:
    password: str
    tenants: dict = field(default_factory=dict)
    groups: dict = field(default_factory=dict)
    entities: dict = field(default_factory=dict)
    periods: dict = field(default_factory=dict)
    users: dict = field(default_factory=dict)


@transaction.atomic
def load(path=None) -> Fixture:
    with open(path or settings.FIXTURE_FILE, encoding="utf-8") as handle:
        data = json.load(handle)
    fx = Fixture(password=data["password"])
    for t in data["tenants"]:
        tenant = Tenant.objects.create(name=t["name"])
        fx.tenants[t["key"]] = tenant
        for g in t["groups"]:
            group = ReportingGroup.objects.create(
                tenant=tenant,
                name=g["name"],
                country=g["country"],
                reporting_currency=g["reporting_currency"],
                consolidation_approach=g["consolidation_approach"],
            )
            fx.groups[g["key"]] = group
            for e in g["entities"]:
                fx.entities[e["key"]] = Entity.objects.create(
                    group=group,
                    name=e["name"],
                    country=e["country"],
                    local_currency=e["local_currency"],
                    legal_identifier=e.get("legal_identifier", ""),
                )
            for p in g["periods"]:
                fx.periods[(g["key"], p["key"])] = ReportingPeriod.objects.create(
                    group=group,
                    name=p["name"],
                    start_date=date.fromisoformat(p["start_date"]),
                    end_date=date.fromisoformat(p["end_date"]),
                    status=p["status"],
                    esrs_version=p["esrs_version"],
                )
        for u in t["users"]:
            user = User.objects.create_user(
                email=u["email"], tenant=tenant, full_name=u["full_name"], password=data["password"], must_change_password=False
            )
            TOTPDevice.objects.create(user=user, name="Fixture authenticator", confirmed=True)
            for r in u["roles"]:
                RoleAssignment.objects.create(
                    user=user,
                    role=r["role"],
                    group=fx.groups[r["group"]],
                    entity=fx.entities[r["entity"]] if r.get("entity") else None,
                    valid_from=date(2026, 1, 1),
                    valid_until=date.fromisoformat(r["valid_until"]) if r.get("valid_until") else None,
                )
            fx.users[u["key"]] = user
    return fx
