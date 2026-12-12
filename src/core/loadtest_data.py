"""Fictional data for the load test (SPEC section 8: at least 50 concurrent users).

Builds one group the size of the real one: 25 entities in 3 sub-consolidations, 3 sites each,
an approved DMA, a started data request with energy answers, and scope 3 amounts.
Users: 1 group admin, 2 group reviewers, 1 auditor, 25 entity managers and 50 entity users.
All names are fictional. Used by `manage.py load_loadtest_data`, never by the normal fixture.
"""

import base64
from dataclasses import dataclass, field
from datetime import date

from django.db import transaction
from django_otp.plugins.otp_totp.models import TOTPDevice

from accounts.models import Role, RoleAssignment, User
from datarequests import services as dr
from materiality import services as dma
from scope3 import services as s3
from tenancy import services as tenancy
from tenancy.models import ReportingGroup, ReportingPeriod, Tenant

PASSWORD = "Loadtest-Only-Password-2026"
ENTITIES = 25
SITES_PER_ENTITY = 3
ENTITY_USERS_PER_ENTITY = 2
REVIEWERS = 2
UNITS = ["Leasing", "Manufacturing", "Trade"]
COUNTRIES = [("NL", "EUR"), ("DE", "EUR"), ("BE", "EUR"), ("FR", "EUR"), ("PL", "PLN")]
# Sub-topics that are material in the load-test DMA: climate, water, circular economy, own workforce, business conduct.
MATERIAL = ("E1.1", "E1.3", "E3.1", "E5.1", "E5.3", "S1.1", "S1.3", "G1.1", "G1.3")
SCOPE3_LINES_PER_ENTITY = 10


@dataclass
class LoadtestData:
    group: ReportingGroup
    period: ReportingPeriod
    users: list = field(default_factory=list)  # dicts: email, role, entity_id, totp_secret


def _user(tenant, email, name, role, group, entity=None):
    user = User.objects.create_user(email=email, tenant=tenant, full_name=name, password=PASSWORD, must_change_password=False)
    device = TOTPDevice.objects.create(user=user, name="Load test authenticator", confirmed=True)
    RoleAssignment.objects.create(
        user=user, role=role, group=group, entity=entity, valid_from=date(2026, 1, 1),
        valid_until=date(2027, 12, 31) if role == Role.AUDITOR else None,
    )
    secret = base64.b32encode(device.bin_key).decode("ascii").rstrip("=")
    return user, {"email": email, "role": role, "entity_id": entity.id if entity else None, "totp_secret": secret}


def _energy_answers(user, entity, data_request, sites, n):
    def rq(key):
        return data_request.requested_questions.filter(question__key=key).first()

    for i, site in enumerate(sites):
        base = 50000 + 1000 * n + 100 * i
        for key, kwargs in [
            ("P2", {"text": "25.62"}),
            ("E1_1", {"value": str(base * 4)}),
            ("E1_2", {"label": "not_applicable", "reason": "No guarantees of origin"}),
            ("E1_3", {"value": str(base // 10)}),
            ("E1_9", {"label": "not_applicable", "reason": "The supplier gives no factor"}),
        ]:
            question = rq(key)
            if question is not None:
                dr.save_answer(user, entity, question, site=site, **kwargs)
    for key, kind, value in [("E1_7", "diesel", 12000 + n), ("E1_8", "r410a", "2.5")]:
        question = rq(key)
        if question is not None:
            dr.save_answer(user, entity, question, kind=kind, value=str(value))


@transaction.atomic
def build(entity_users_per_entity=ENTITY_USERS_PER_ENTITY) -> LoadtestData:
    tenant = Tenant.objects.create(name="Load Test Tenant")
    group = ReportingGroup.objects.create(
        tenant=tenant, name="Loadtest Holding Group", country="NL", reporting_currency="EUR",
        consolidation_approach="financial_control",
    )
    period = ReportingPeriod.objects.create(
        group=group, name="FY2026", start_date=date(2026, 1, 1), end_date=date(2026, 12, 31), status="open",
        esrs_version="Delegated Regulation (EU) 2026/1563",
    )
    data = LoadtestData(group=group, period=period)
    admin, info = _user(tenant, "admin@loadtest.example", "Load Admin", Role.GROUP_ADMIN, group)
    data.users.append(info)
    for i in range(REVIEWERS):
        data.users.append(_user(tenant, f"reviewer{i + 1}@loadtest.example", f"Load Reviewer {i + 1}", Role.GROUP_REVIEWER, group)[1])
    data.users.append(_user(tenant, "auditor@audit.loadtest.example", "Load Auditor", Role.AUDITOR, group)[1])

    units = [tenancy.create_unit(admin, group, name) for name in UNITS]
    entities = []
    for n in range(ENTITIES):
        country, currency = COUNTRIES[n % len(COUNTRIES)]
        entities.append(tenancy.create_entity(
            admin, group, name=f"Loadtest Entity {n + 1:02d}", country=country, local_currency=currency,
            legal_identifier=f"LT-TEST-{n + 1:04d}", unit=units[n % len(units)],
        ))

    assessment = dma.start_assessment(admin, group, period)
    for item in assessment.items.select_related("sub_topic"):
        dma.assess_item(admin, item, 4 if item.code in MATERIAL else 1, 1, "Load test workshop, 12 Nov 2026.")
    dma.approve(admin, assessment)
    data_request = dr.start_request(admin, group, period, date(2027, 3, 31))
    s3.load_proposed_list(admin, group)
    spend_categories = list(group.spend_categories.filter(is_active=True))

    for n, entity in enumerate(entities):
        manager, info = _user(tenant, f"manager{n + 1:02d}@loadtest.example", f"Load Manager {n + 1:02d}", Role.ENTITY_MANAGER, group, entity)
        data.users.append(info)
        for k in range(entity_users_per_entity):
            data.users.append(_user(
                tenant, f"user{n + 1:02d}-{k + 1}@loadtest.example", f"Load User {n + 1:02d}-{k + 1}", Role.ENTITY_USER, group, entity,
            )[1])
        sites = [
            dr.add_site(manager, entity, f"Site {n + 1:02d}-{i + 1}", "production" if i == 0 else "office", entity.country)
            for i in range(SITES_PER_ENTITY)
        ]
        _energy_answers(manager, entity, data_request, sites, n)
        for i in range(SCOPE3_LINES_PER_ENTITY):
            s3.save_line(
                manager, entity, spend_category=spend_categories[i % len(spend_categories)],
                amount=f"{10000 + 750 * i + 13 * n}.00", currency="EUR", supplier_country="NLD", period=period,
            )
    return data
