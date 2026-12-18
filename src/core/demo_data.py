"""Fictional demo data for testing the tool by hand (`manage.py load_demo`, `make demo`).

One group with 3 entities in 2 sub-consolidations. Everything is material in the double materiality assessment (DMA),
the data request is started, and every question of every entity has a fictional answer, so the progress screens and the
results are full from the first minute. The scope 3 amounts are filled and a calculation run is done.
Nothing is submitted: the tester can submit, reopen and review.

All values are fictional and invented by hand. They are NOT calculated by AI and they are not real company data.
All answers and amounts are saved through the same services as the screens, so the audit trail is complete.
Used by `manage.py load_demo`, never by the normal fixture or the tests of other steps.
"""

import base64
from dataclasses import dataclass, field
from datetime import date

from django.db import transaction
from django_otp.plugins.otp_totp.models import TOTPDevice

from accounts.models import Role, RoleAssignment, User
from calculations import services as calc
from datarequests import services as dr
from datarequests.kinds import SEP, keys_of
from datarequests.models import AnswerLabel, AnswerType
from disclosures import services as disclosures
from disclosures import structure
from materiality import services as dma
from scope3 import services as s3
from tenancy import services as tenancy
from tenancy.models import ReportingGroup, ReportingPeriod, Tenant

PASSWORD = "Demo-Only-Password-2026"
SOURCE = "Demo data (fictional)"
DEADLINE = date(2027, 3, 31)

# All entities are in the Netherlands: the official factor files in the tool have a location-based and a gas factor only
# for NL (see the factor libraries). Entities in other countries show "factor missing", which is correct but looks broken.
# name, country, local currency, unit, headcount, scale in percent (size of the entity), sites
ENTITIES = [
    {"name": "Demo Machining B.V.", "country": "NL", "currency": "EUR", "unit": "Manufacturing", "headcount": 120, "scale": 100,
     "sites": [("Plant Eindhoven", "production", "NL"), ("Office Eindhoven", "office", "NL")]},
    {"name": "Demo Drives B.V.", "country": "NL", "currency": "EUR", "unit": "Manufacturing", "headcount": 80, "scale": 70,
     "sites": [("Plant Tilburg", "production", "NL"), ("Warehouse Breda", "warehouse", "NL")]},
    {"name": "Demo Logistics B.V.", "country": "NL", "currency": "EUR", "unit": "Trade", "headcount": 50, "scale": 40,
     "sites": [("Hub Venlo", "warehouse", "NL"), ("Office Venlo", "office", "NL")]},
]
UNITS = ["Manufacturing", "Trade"]
KEY_MATERIALS = [("Steel", "Structural steel for machine frames", "Iron ore, coal"),
                 ("Aluminium", "Sheet and cast aluminium", "Bauxite")]
POLLUTANTS = [("air", "Nitrogen oxides (NOx)"), ("water", "Total suspended solids"), ("soil", "Mineral oil residues")]
IRO_TEXT = {
    "impact": "Our operations cause greenhouse gas emissions and other effects on people and the environment.",
    "risk": "Changes in rules or in the market can raise our costs.",
}
SCOPE3_LINES_PER_ENTITY = 12


@dataclass
class DemoData:
    group: ReportingGroup
    period: ReportingPeriod
    entities: list = field(default_factory=list)
    users: list = field(default_factory=list)  # dicts: email, role, entity, totp_secret


def _user(tenant, email, name, role, group, entity=None):
    user = User.objects.create_user(email=email, tenant=tenant, full_name=name, password=PASSWORD, must_change_password=False)
    device = TOTPDevice.objects.create(user=user, name="Demo authenticator", confirmed=True)
    RoleAssignment.objects.create(
        user=user, role=role, group=group, entity=entity, valid_from=date(2026, 1, 1),
        valid_until=date(2027, 12, 31) if role == Role.AUDITOR else None,
    )
    secret = base64.b32encode(device.bin_key).decode("ascii").rstrip("=")
    return user, {"email": email, "role": role, "entity": entity.name if entity else "", "totp_secret": secret}


# Values -----------------------------------------------------------------------------------------------------------
# Hand-made, plausible, and consistent with each other: the part is never more than the whole (guarantees of origin
# <= electricity bought, fed into the grid <= made on site, secondary <= total, paid in time <= all invoices, and so on).

def _pct(number, percent):
    return number * percent // 100


def value_for(question, kind, entity_spec, site_spec, site_index):
    """(value, text, label, reason) for one cell. Whole numbers where a count of people or cases is asked."""
    key, scale, head = question.key, entity_spec["scale"], entity_spec["headcount"]
    site_scale = scale if site_index == 0 else _pct(scale, 35)  # the production site uses most of the energy
    parts = kind.split(SEP) if kind else []
    text, label, reason = "", AnswerLabel.MEASURED, ""

    def out(value):
        return str(value), text, label, reason

    # Entity profile and energy per site (E1)
    if key == "P2":
        return "", "25.62", label, reason  # NACE: machining of metals
    if key == "E1_12":
        return "", site_spec[2], label, reason
    if key == "E1_1":
        return out(_pct(400000, site_scale))
    if key == "E1_2":
        text = "Example Energy"
        return out(_pct(400000, site_scale) // 2)
    if key == "E1_9":
        text = "Fuel mix disclosure 2026, Example Energy"
        return out("0.312")
    if key == "E1_3":
        return out(_pct(18000, site_scale) if site_index == 0 else _pct(6000, site_scale))
    if key == "E1_4":
        base = {"heating_oil": 2500, "lpg": 1200, "diesel": 3000, "other_fuel": 400, "coal": 800, "other_fossil_fuel": 150}
        return out(_pct(base[kind], site_scale))
    if key == "E1_5":
        if site_index == 0:
            label, reason = AnswerLabel.ESTIMATED, "Based on the invoices of 10 months, scaled to a full year."
        return out(_pct(640, site_scale))
    if key == "E1_10":
        if site_spec[1] == "production":
            label, reason = AnswerLabel.NOT_APPLICABLE, "This site has no cooling from a network."
            return "", "", label, reason
        return out(_pct(120, site_scale))
    if key == "E1_6":
        return out(_pct(95000, site_scale) if site_spec[1] != "office" else _pct(20000, site_scale))
    if key == "E1_13":
        return out(_pct(30000, site_scale) if site_spec[1] != "office" else _pct(2000, site_scale))
    if key == "E1_11":
        return out(_pct(48000, site_scale) if site_index == 0 else 0)
    if key == "E1_7":
        return out({"diesel": _pct(12000, scale), "petrol": _pct(5000, scale), "ev_electricity": _pct(9000, scale)}[kind])
    if key == "E1_8":
        base = {"r32": 2, "r134a": 1, "r404a": 3, "r407c": 0, "r410a": 3, "r1234yf": 1, "other_refrigerant": 0}
        return out(_pct(base[kind] * 100, scale) / 100)

    # Water per site (E3)
    if key.startswith("E3_"):
        base = {"E3_1": 14000, "E3_2": 9000, "E3_3": 2500, "E3_4": 300}[key]
        return out(_pct(base, site_scale))

    # Pollution (E2)
    if key == "E2_1":
        return out(_pct(1200, site_scale) / 10)
    if key == "E2_2":
        return out({"microplastics_used": 40, "microplastics_released": 2}[kind])
    if key == "E2_3":
        return out(_pct({"soc_procured": 900, "soc_manufactured": 400, "soc_placed_on_market": 350, "soc_released": 15}[kind], scale))
    if key in ("E2_4", "E2_5"):
        step = {"procured": 60, "manufactured": 30, "placed_on_market": 25, "released": 3, "used": 50}[parts[1]]
        return out(_pct(step + int(parts[0][-2:]), scale))

    # Circular economy (E5)
    if key == "E5_1":
        hazard = 4 if parts[0] == "hazardous" else 30
        share = {"preparation_for_reuse": 5, "recycling": 40, "other_recovery": 10, "incineration": 15, "landfill": 5,
                 "other_disposal": 3, "unknown": 1}[parts[1]]
        if parts[1] == "other_recovery":
            text = "Energy recovery in a waste plant"
        return out(_pct(hazard * share * 10, scale) / 10)
    if key == "E5_2":
        return out(0)
    if key == "E5_3":
        total = _pct(600 + 150 * (int(parts[0][2:]) % 2), scale)
        return out(total if parts[1] == "total" else _pct(total, 22))

    # Own workforce (S1)
    cells = {"male": 45, "female": 40, "other": 1, "not_reported": 0}
    if key == "S1_1":
        permanent = parts[1] == "permanent"
        share = cells[parts[0]]
        return out(_pct(head, share) if permanent else _pct(head, share) // 3)
    permanent_total = sum(_pct(head, s) for s in cells.values())
    total = permanent_total + sum(_pct(head, s) // 3 for s in cells.values())
    if key == "S1_2":
        return out(_pct(total, 4))
    if key == "S1_3":
        return out(_pct(permanent_total, 96))
    if key == "S1_4":
        return out(_pct(permanent_total, 7))
    if key == "S1_5":
        return out(_pct(total, 12))
    if key == "S1_6":
        return out(_pct(total, 80))
    if key == "S1_7":
        return out(_pct(total, 90))
    if key == "S1_8":
        return out(_pct(total, 3))
    if key == "S1_9":
        return out(_pct(total, 3))
    if key == "S1_10":
        return out(_pct(total, 85))
    if key == "S1_11":
        return out(total * 14)
    if key == "S1_12":
        return out(total if kind == "employee" else _pct(total, 12))
    if key == "S1_13":
        return out(0)
    if key == "S1_14":
        return out(0)
    if key == "S1_15":
        return out({"employee": 3, "non_employee": 1}[kind] if scale >= 70 else 1 if kind == "employee" else 0)
    if key == "S1_16":
        return out(total * 1650 if kind == "employee" else _pct(total, 12) * 1650)
    if key == "S1_17":
        return out(1)
    if key == "S1_18":
        return out(34 if scale >= 70 else 12)
    if key == "S1_19":
        return out(total)
    if key == "S1_20":
        pay = {"male": 3400000, "female": 3000000}[parts[0]]
        hours = {"male": 74000, "female": 65000}[parts[0]]
        return out(_pct(pay if parts[1] == "gross_pay" else hours, 100 * head // 120))
    if key == "S1_21":
        return out(0)
    if key == "S1_22":
        return out(0)
    if key == "S1_23":
        return out(0)

    # Business conduct (G1)
    if key in ("G1_1", "G1_2", "G1_5"):
        return out(0)
    if key == "G1_3":
        return out(0)
    if key == "G1_4":
        return out(4000 if kind == "all_invoices" else 3600) if scale >= 100 else out(
            _pct(4000, scale) if kind == "all_invoices" else _pct(3600, scale))
    raise KeyError(f"No demo value for question {key}")


# Build ------------------------------------------------------------------------------------------------------------

def _fill_entity(actor, data_request, entity, spec, sites, site_specs):
    """Answer every open cell of the entity, until the progress check finds nothing left."""
    for _ in range(3):  # a second pass picks up kinds that exist only after the group lists are filled
        statuses = dr.entity_status(data_request, entity)
        todo = 0
        for status in statuses:
            question = status.question
            if question.answer_type == AnswerType.SITES:
                continue
            kinds = keys_of(question, data_request) or [""]
            for slot in status.slots:
                site = slot.site
                site_index = sites.index(site) if site is not None else 0
                site_spec = site_specs[site_index]
                done = {a.kind for a in slot.answers}
                for kind in kinds:
                    if kind in done or any(a.label == AnswerLabel.NOT_APPLICABLE for a in slot.answers):
                        continue
                    value, text, label, reason = value_for(question, kind, spec, site_spec, site_index)
                    dr.save_answer(actor, entity, status.requested_question, site=site, kind=kind,
                                   value=value or None, text=text, label=label, reason=reason, source=SOURCE)
                    todo += 1
        if not todo:
            return


@transaction.atomic
def build() -> DemoData:
    tenant = Tenant.objects.create(name="Demo Tenant")
    group = ReportingGroup.objects.create(
        tenant=tenant, name="Demo Industrial Group", country="NL", reporting_currency="EUR",
        consolidation_approach="financial_control",
    )
    period = ReportingPeriod.objects.create(
        group=group, name="FY2026", start_date=date(2026, 1, 1), end_date=date(2026, 12, 31), status="open",
        esrs_version="Delegated Regulation (EU) 2026/1563",
    )
    data = DemoData(group=group, period=period)
    admin, info = _user(tenant, "admin@demo.example", "Demo Admin", Role.GROUP_ADMIN, group)
    data.users.append(info)
    data.users.append(_user(tenant, "reviewer@demo.example", "Demo Reviewer", Role.GROUP_REVIEWER, group)[1])
    data.users.append(_user(tenant, "auditor@audit.demo.example", "Demo Auditor", Role.AUDITOR, group)[1])

    units = {name: tenancy.create_unit(admin, group, name) for name in UNITS}
    entities, managers = [], []
    for n, spec in enumerate(ENTITIES):
        entity = tenancy.create_entity(
            admin, group, name=spec["name"], country=spec["country"], local_currency=spec["currency"],
            legal_identifier=f"DEMO-TEST-{n + 1:04d}", unit=units[spec["unit"]],
        )
        entities.append(entity)
        manager, info = _user(tenant, f"manager{n + 1}@demo.example", f"Demo Manager {n + 1}", Role.ENTITY_MANAGER, group, entity)
        managers.append(manager)
        data.users.append(info)
        data.users.append(_user(tenant, f"user{n + 1}@demo.example", f"Demo User {n + 1}", Role.ENTITY_USER, group, entity)[1])
    data.entities = entities

    # Everything is material: high scores, a justification, and one impact and one risk as examples.
    assessment = dma.start_assessment(admin, group, period)
    for item in assessment.items.select_related("sub_topic"):
        dma.assess_item(admin, item, 4, 4, "Demo workshop with fictional scores. All sub-topics are material.")
    first = {}
    for item in assessment.items.select_related("sub_topic__topic"):
        first.setdefault(item.sub_topic.topic.code, item)
    for item in first.values():
        dma.add_iro(admin, item, description=IRO_TEXT["impact"], iro_type="impact", actuality="actual", effect="negative",
                    value_chain_location="own_operations", time_horizon="short")
        dma.add_iro(admin, item, description=IRO_TEXT["risk"], iro_type="risk", value_chain_location="own_operations",
                    time_horizon="medium")
    dma.approve(admin, assessment)

    # Start questions and group lists that switch more questions on: everything is asked.
    sections = {topic: disclosures.start_section(admin, group, period, topic) for topic in ("E1", "E2", "E5", "S1")}
    disclosures.set_switch(admin, sections["E1"], structure.HIGH_IMPACT, True)
    disclosures.set_switch(admin, sections["E2"], structure.MAKES_SUBSTANCES, True)
    disclosures.set_switch(admin, sections["E2"], structure.USES_SUBSTANCES, True)
    disclosures.set_switch(admin, sections["S1"], structure.NON_EMPLOYEES, True)
    disclosures.set_switch(admin, sections["S1"], structure.ADEQUATE_WAGE, False)
    for name, description, raw in KEY_MATERIALS:
        disclosures.save_key_material(admin, sections["E5"], name, description, raw)
    for medium, name in POLLUTANTS:
        disclosures.add_pollutant(admin, sections["E2"], medium, name=name)

    data_request = dr.start_request(admin, group, period, DEADLINE)
    s3.load_proposed_list(admin, group)
    spend_categories = list(group.spend_categories.filter(is_active=True))
    for n, (entity, manager, spec) in enumerate(zip(entities, managers, ENTITIES)):
        sites = [dr.add_site(manager, entity, name, kind, country) for name, kind, country in spec["sites"]]
        _fill_entity(manager, data_request, entity, spec, sites, spec["sites"])
        for i in range(SCOPE3_LINES_PER_ENTITY):
            estimated = i == 3
            s3.save_line(
                manager, entity, spend_category=spend_categories[i % len(spend_categories)],
                amount=f"{(8000 + 1250 * i + 410 * n) * spec['scale'] // 100}.00", currency=spec["currency"],
                supplier_country="NLD", period=period, description="Demo purchase (fictional)",
                label="estimated" if estimated else "measured",
                reason="Estimated from the yearly total of a supplier." if estimated else "",
            )
    calc.run_calculation(admin, group)
    return data
