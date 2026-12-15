"""Scope 3 by manual entry of amounts (SPEC 6.2 and 6.3, tasks/step-06-scope3.md). Expected values are calculated by
hand in tests/fixtures/step06_scope3.json."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from django.db import DatabaseError, transaction
from django.urls import reverse

from access.policy import AccessDenied, Action, decide
from audit.models import AuditAction, AuditLogEntry
from calculations import engine, services as calc
from core.texts import t
from datarequests import services as dr
from factors.extract import CO2EF_WTT_MAP, CORNERSTONE_MAP, extract_co2emissiefactoren, extract_cornerstone, extract_path
from factors.models import EeioLocation, EeioSector, EmissionFactor, ExchangeRate, FactorLibraryVersion
from scope3 import services
from scope3.models import Scope3Category, Scope3Submission, SpendCategory, SpendLine
from tests.test_calculations import answered, period, request_  # noqa: F401  (pytest fixtures of the step 05 scenario)

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "step06_scope3.json").read_text(encoding="utf-8"))


# Reference data ------------------------------------------------------------------------------------

@pytest.mark.parametrize("map_path, extractor", [(CORNERSTONE_MAP, extract_cornerstone), (CO2EF_WTT_MAP, extract_co2emissiefactoren)])
def test_extract_matches_the_official_file(map_path, extractor):
    stored = json.loads(extract_path(map_path).read_text(encoding="utf-8"))
    assert extractor(map_path) == stored


def test_cornerstone_is_loaded_and_released(db):
    library = services.cornerstone()
    assert library.is_released and library.file_name.startswith("Cornerstone_EEIO_v1-2026")
    assert EeioSector.objects.filter(library_version=library).count() == 406
    assert EeioSector.objects.filter(library_version=library, has_factors=False).get().code == "4200ID"
    assert set(EeioSector.objects.filter(is_blocked=True).values_list("code", flat=True)) == {
        "221100", "221200", "211000", "212100", "324110", "324190", "424700"}
    assert EeioLocation.objects.filter(library_version=library).count() == 249
    assert library.factors.count() == 68850
    steel = EmissionFactor.objects.get(library_version=library, code="eeio.331110", location="NLD")
    assert steel.value == Decimal("1.02") and steel.unit == "USD" and steel.price_basis == "purchaser"
    assert steel.gwp_set == "IPCC AR6" and steel.year == 2026
    assert ExchangeRate.objects.get(library_version=library, currency="EUR").units_per_usd == Decimal("0.85878")
    wtt = FactorLibraryVersion.objects.get(name=services.WTT[0])
    assert wtt.is_released and wtt.factors.get(code="wtt.heat").value == Decimal("6.14")


def test_released_reference_data_cannot_change(db):
    sector = EeioSector.objects.first()
    rate = ExchangeRate.objects.first()
    for change in [
        lambda: EeioSector.objects.filter(pk=sector.pk).update(is_blocked=True),
        lambda: ExchangeRate.objects.filter(pk=rate.pk).update(units_per_usd=Decimal("2")),
        lambda: EeioLocation.objects.filter(code="NLD").delete(),
        lambda: ExchangeRate.objects.create(library_version=rate.library_version, currency="XXX", year=2026, units_per_usd=1),
    ]:
        with pytest.raises(DatabaseError), transaction.atomic():
            change()


# Scenario ------------------------------------------------------------------------------------------

@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def short_list(fx, group, request_):  # noqa: F811
    services.load_proposed_list(fx.users["admin"], group)
    return {sc.name: sc for sc in group.spend_categories.all()}


def _category(group, key):
    return group.spend_categories.get(name=t(f"scope3.proposal.{key}"))


@pytest.fixture
def amounts(fx, group, answered, short_list):  # noqa: F811
    users = {"A": fx.users["user_a"], "B": fx.users["user_b"]}
    out = []
    for line in FIXTURE["lines"]:
        out.append(
            services.save_line(
                users[line["entity"]],
                fx.entities[line["entity"]],
                spend_category=_category(group, line["proposal"]),
                amount=line["amount"],
                currency=line["currency"],
                supplier_country=line["country"],
                description=line.get("description", ""),
                label=line.get("label", "measured"),
                reason=line.get("reason", ""),
            )
        )
    return out


@pytest.fixture
def run(fx, group, amounts):
    services.submit(fx.users["manager_a"], fx.entities["A"], True)
    return calc.run_calculation(fx.users["admin"], group)


def test_proposed_list_is_loaded_once(fx, group, short_list):
    assert len(short_list) == 32
    steel = _category(group, "steel_iron")
    assert (steel.scope3_number, steel.sector_code) == (1, "331110")
    assert services.load_proposed_list(fx.users["admin"], group) == 0
    assert AuditLogEntry.objects.filter(object_type="scope3.SpendCategory", action=AuditAction.CREATE).count() == 32


def test_every_spend_line_matches_the_hand_calculation(fx, run):
    rows = list(run.emissions.filter(scope=3, method="spend_based").select_related("spend_line"))
    assert len(rows) == len(FIXTURE["lines"])
    for expected in FIXTURE["lines"]:
        found = [
            r for r in rows
            if r.entity_id == fx.entities[expected["entity"]].id and r.spend_line.amount == Decimal(expected["amount"])
            and r.spend_line.supplier_country == expected["country"]
        ]
        assert len(found) == 1, expected
        row = found[0]
        assert row.scope3_category == expected["scope3"]
        assert row.amount_usd == Decimal(expected["usd"]), (expected, row.amount_usd)
        if "kg" in expected:
            assert row.status == "ok" and row.kg_co2e == Decimal(expected["kg"]), (expected, row.kg_co2e)
            assert row.factor_value == Decimal(expected["factor"])
        else:
            assert row.status == expected["status"] and row.kg_co2e is None


def test_category3_matches_the_hand_calculation(fx, run):
    rows = list(run.emissions.filter(scope=3, method="average_data").select_related("site"))
    assert len(rows) == len(FIXTURE["expected_category3"])
    for expected in FIXTURE["expected_category3"]:
        found = [
            r for r in rows
            if r.entity_id == fx.entities[expected["entity"]].id and r.question_key == expected["q"]
            and r.kind == expected.get("kind", "") and ("site" not in expected or r.site.name == expected["site"])
        ]
        assert len(found) == 1, expected
        row = found[0]
        assert row.scope3_category == 3
        if "kg" in expected:
            assert row.status == "ok" and row.kg_co2e == Decimal(expected["kg"])
            assert row.factor_source == "CO2emissiefactoren.nl (well-to-tank) 2026 (downloaded 2026-12-09)"
        else:
            assert row.status == expected["status"] and row.kg_co2e is None


def test_totals_match_the_hand_calculation(fx, run):
    for key, expected in FIXTURE["expected_scope3_tonnes"].items():
        s = calc.summary(run.emissions.filter(entity=fx.entities[key]))
        assert s["tonnes"]["scope3"] == Decimal(expected), key
    by_category = calc.scope3_by_category(run.emissions.all())
    for number, expected in FIXTURE["expected_by_category_tonnes"].items():
        assert by_category[int(number)]["tonnes"] == Decimal(expected), number
    assert by_category[1]["missing"] == 1


def test_scope1_and_2_are_unchanged(fx, run):
    s = calc.summary(run.emissions.filter(entity=fx.entities["A"]))
    assert s["tonnes"]["scope1"] == Decimal("80.56576") and s["tonnes"]["scope2_market"] == Decimal("70.29895")


def test_each_spend_line_shows_its_origin(fx, run):
    row = run.emissions.get(spend_line__amount=Decimal("23500.50"))
    assert row.unit == "CNY" and row.quantity == Decimal("23500.50") and row.exchange_rate == Decimal("6.8374")
    assert row.factor.library_version.name == "Cornerstone EEIO" and row.factor.location == "CHN"
    assert row.factor_source == "Cornerstone EEIO v1-2026 (Final Version)" and row.factor_unit == "kg CO2e/USD"
    assert row.factor_basis == "cradle-to-gate" and row.factor.price_basis == "purchaser"
    assert row.data_quality == "estimated_spend_based"
    assert row.entered_by == fx.users["user_a"] and row.entered_at is not None
    names = {lib["name"] for lib in run.libraries}
    assert {"Cornerstone EEIO", "CO2emissiefactoren.nl (well-to-tank)"} <= names
    assert run.scope3_submitted_entities == [fx.entities["A"].id]


def test_no_double_counting(fx, run):
    """Every amount gives exactly one result line; energy and fuel sectors cannot be chosen."""
    spend_ids = list(run.emissions.filter(spend_line__isnull=False).values_list("spend_line_id", flat=True))
    assert sorted(spend_ids) == sorted(SpendLine.objects.values_list("id", flat=True))
    for code in ["221100", "221200", "324110", "424700"]:
        with pytest.raises(services.Scope3Error, match="blocked_sector"):
            services.add_spend_category(fx.users["admin"], fx.groups["northwind"], f"Energy {code}", 1, code)
    for number in [3, 9, 13, 14, 15]:
        with pytest.raises(services.Scope3Error, match="number_not_spend_based"):
            services.add_spend_category(fx.users["admin"], fx.groups["northwind"], f"Other {number}", number, "331110")
    with pytest.raises(services.Scope3Error, match="unknown_sector"):
        services.add_spend_category(fx.users["admin"], fx.groups["northwind"], "Customs", 1, "4200ID")


def test_category3_is_skipped_when_not_relevant(fx, group, amounts, period):  # noqa: F811
    services.set_category_status(fx.users["admin"], period, 3, "not_relevant", "Tested: no energy use.")
    run = calc.run_calculation(fx.users["admin"], group)
    assert not run.emissions.filter(method="average_data").exists()


# Engine rules ---------------------------------------------------------------------------------------

def _s(currency="EUR", country="NLD", sector="331110", amount="100.00"):
    return engine.SpendIn(1, 1, 1, sector, Decimal(amount), currency, country)


def test_currency_without_rate_gives_a_message():
    factor = engine.FactorIn(1, "eeio.331110", "NLD", Decimal("1"), "USD", "s", "b")
    line = engine.calculate_spend([_s(currency="XXX")], [factor], {"EUR": Decimal("0.85878")})[0]
    assert line.status == "rate_missing" and line.kg_co2e is None


def test_country_without_factor_gives_a_message_and_no_region_fallback():
    factor = engine.FactorIn(1, "eeio.331110", "WEUR", Decimal("1"), "USD", "s", "b")
    line = engine.calculate_spend([_s(country="ABW")], [factor], {"EUR": Decimal("1")})[0]
    assert line.status == "factor_missing" and line.kg_co2e is None and line.amount_usd == Decimal("100")


def test_service_refuses_currency_country_and_amount_errors(fx, group, short_list):
    steel = _category(group, "steel_iron")
    entity = fx.entities["A"]
    base = {"spend_category": steel, "amount": "10", "currency": "EUR", "supplier_country": "NLD"}
    for change, key in [
        ({"currency": "XXX"}, "currency"), ({"supplier_country": "NL"}, "country"), ({"amount": "0"}, "amount"),
        ({"amount": "-5"}, "amount"), ({"amount": "1.234"}, "amount"), ({"amount": "abc"}, "amount"),
        ({"label": "estimated"}, "reason_required"),
    ]:
        with pytest.raises(services.Scope3Error, match=key):
            services.save_line(fx.users["user_a"], entity, **{**base, **change})
    services.set_spend_category_active(fx.users["admin"], steel, False)
    steel.refresh_from_db()
    with pytest.raises(services.Scope3Error, match="spend_category"):
        services.save_line(fx.users["user_a"], entity, **base)


def test_amounts_need_a_data_request(fx, group):
    services.add_spend_category(fx.users["admin"], group, "Steel", 1, "331110")
    with pytest.raises(services.Scope3Error, match="no_data_request"):
        services.save_line(fx.users["user_a"], fx.entities["A"], spend_category=group.spend_categories.get(),
                           amount="10", currency="EUR", supplier_country="NLD")


def test_default_supplier_country_is_the_entity_country(fx):
    assert services.default_country(fx.entities["A"]) == "NLD" and services.default_country(fx.entities["B"]) == "DEU"


# Scope 3 categories --------------------------------------------------------------------------------

def test_all_15_categories_have_a_status(fx, period):  # noqa: F811
    rows = services.categories(period)
    assert [c.number for c in rows] == list(range(1, 16))
    assert all(c.status for c in rows)
    assert {c.number for c in rows if c.status == "relevant"} == {1, 2, 3, 4, 5, 6, 7, 8}


def test_not_relevant_needs_a_reason_and_is_logged(fx, period):  # noqa: F811
    admin = fx.users["admin"]
    with pytest.raises(services.Scope3Error, match="reason_required"):
        services.set_category_status(admin, period, 13, "not_relevant", "  ")
    services.set_category_status(admin, period, 13, "not_relevant", "We do not lease out assets.")
    row = Scope3Category.objects.get(period=period, number=13)
    assert row.status == "not_relevant" and row.updated_by == admin
    entry = AuditLogEntry.objects.filter(object_type="scope3.Scope3Category").last()
    assert entry.old_value["status"] == "not_calculated" and entry.new_value["status"] == "not_relevant"


def test_categories_9_to_15_can_be_relevant(fx, period):  # noqa: F811  (owner decision 15 December 2026, step 74)
    for number in range(9, 16):
        services.set_category_status(fx.users["admin"], period, number, "relevant")
        assert Scope3Category.objects.get(period=period, number=number).status == "relevant"
    with pytest.raises(services.Scope3Error, match="status_not_allowed"):
        services.set_category_status(fx.users["admin"], period, 9, "calculated")


def test_category_with_active_spend_categories_cannot_be_not_relevant(fx, group, period, short_list):  # noqa: F811
    with pytest.raises(services.Scope3Error, match="active_spend_categories"):
        services.set_category_status(fx.users["admin"], period, 7, "not_relevant", "No allowances.")
    services.set_spend_category_active(fx.users["admin"], _category(group, "commuting_allowances"), False)
    services.set_category_status(fx.users["admin"], period, 7, "not_relevant", "No allowances.")
    with pytest.raises(services.Scope3Error, match="category_not_relevant"):
        services.set_spend_category_active(fx.users["admin"], _category(group, "commuting_allowances"), True)


# Rights, isolation, lock and audit -----------------------------------------------------------------

@pytest.mark.parametrize("role", ["reviewer", "auditor", "manager_a", "user_a", "dual", "other_admin"])
def test_only_group_admin_manages_scope3(fx, group, period, request_, role):  # noqa: F811
    user = fx.users[role]
    for call in [
        lambda: services.load_proposed_list(user, group),
        lambda: services.add_spend_category(user, group, "Steel", 1, "331110"),
        lambda: services.set_category_status(user, period, 13, "not_relevant", "x"),
    ]:
        with pytest.raises(AccessDenied):
            call()


@pytest.mark.parametrize("role", ["reviewer", "auditor", "manager_a", "user_a", "dual", "other_admin"])
def test_group_screens_refuse_changes(fx, client_for, group, short_list, role):
    client = client_for(fx.users[role])
    sc = _category(group, "steel_iron")
    posts = [
        reverse("scope3:load_proposal", args=[group.id]),
        reverse("scope3:spend_category_add", args=[group.id]),
        reverse("scope3:category_status", args=[group.id, 13]),
        reverse("scope3:spend_category_rename", args=[sc.id]),
        reverse("scope3:spend_category_toggle", args=[sc.id]),
    ]
    for url in posts:
        assert client.post(url, {"name": "x", "status": "not_relevant", "reason": "x"}).status_code in (403, 404), url
    expected = (200,) if role in ("reviewer", "auditor") else (403, 404)  # 404: another customer (security audit F3)
    assert client.get(reverse("scope3:overview", args=[group.id])).status_code in expected


@pytest.mark.parametrize("role", ["user_a", "manager_a", "other_admin"])
def test_entity_a_cannot_see_or_change_amounts_of_b(fx, client_for, group, amounts, role):
    client = client_for(fx.users[role])
    b = fx.entities["B"]
    line_b = SpendLine.objects.filter(entity=b).first()
    steel = _category(group, "steel_iron")
    data = {"spend_category": steel.id, "amount": "5", "currency": "EUR", "supplier_country": "DEU", "label": "measured"}
    assert client.get(reverse("scope3:entity", args=[b.id])).status_code in (403, 404)
    assert client.post(reverse("scope3:line_add", args=[b.id]), data).status_code in (403, 404)
    assert client.post(reverse("scope3:line_edit", args=[b.id, line_b.id]), data).status_code in (403, 404)
    assert client.post(reverse("scope3:line_delete", args=[line_b.id])).status_code in (403, 404)
    assert client.post(reverse("scope3:submit", args=[b.id]), {"third_party_confirmed": "on"}).status_code in (403, 404)
    assert client.post(reverse("scope3:reopen", args=[b.id]), {"reason": "x"}).status_code in (403, 404)
    line_b.refresh_from_db()
    assert line_b.amount != Decimal("5") and not Scope3Submission.objects.filter(entity=b).exists()


def test_line_of_another_entity_cannot_be_edited_through_own_entity(fx, client_for, group, amounts):
    line_b = SpendLine.objects.filter(entity=fx.entities["B"]).first()
    steel = _category(group, "steel_iron")
    data = {"spend_category": steel.id, "amount": "5", "currency": "EUR", "supplier_country": "DEU", "label": "measured"}
    response = client_for(fx.users["user_a"]).post(reverse("scope3:line_edit", args=[fx.entities["A"].id, line_b.id]), data)
    assert response.status_code == 404


@pytest.mark.parametrize("role", ["reviewer", "auditor"])
def test_group_roles_read_but_do_not_enter_amounts(fx, role, amounts):
    user, a = fx.users[role], fx.entities["A"]
    assert decide(user, Action.VIEW_ENTITY_DATA, a)
    assert not decide(user, Action.EDIT_SCOPE3, a) and not decide(user, Action.SUBMIT_SCOPE3, a)


def test_only_the_entity_manager_submits(fx, amounts):
    with pytest.raises(AccessDenied):
        services.submit(fx.users["user_a"], fx.entities["A"], True)


def test_submit_needs_confirmation_and_is_logged(fx, amounts):
    a = fx.entities["A"]
    with pytest.raises(services.Scope3Error, match="confirm_third_party"):
        services.submit(fx.users["manager_a"], a, False)
    submission = services.submit(fx.users["manager_a"], a, True)
    assert submission.third_party_confirmed and submission.is_locked
    entry = AuditLogEntry.objects.filter(action=AuditAction.SUBMIT, object_type="scope3.Scope3Submission").last()
    assert entry.new_value == {"status": "submitted", "third_party_confirmed": True}


def test_submit_needs_at_least_one_amount(fx, short_list):
    with pytest.raises(services.Scope3Error, match="no_lines"):
        services.submit(fx.users["manager_a"], fx.entities["A"], True)


def test_lock_after_submission_is_separate_from_energy(fx, group, amounts):
    a, user = fx.entities["A"], fx.users["user_a"]
    services.submit(fx.users["manager_a"], a, True)
    line = SpendLine.objects.filter(entity=a).first()
    with pytest.raises(AccessDenied):
        services.save_line(user, a, spend_category=line.spend_category, amount="1", currency="EUR", supplier_country="NLD")
    with pytest.raises(AccessDenied):
        services.delete_line(user, line)
    assert decide(user, Action.EDIT_ENTITY_DATA, a)  # the energy questions are still open
    assert not decide(fx.users["manager_a"], Action.REOPEN_SCOPE3, a)
    with pytest.raises(services.Scope3Error):
        services.reopen(fx.users["admin"], a, " ")
    services.reopen(fx.users["admin"], a, "Steel amount was in the wrong currency.")
    assert decide(user, Action.EDIT_SCOPE3, a)
    entry = AuditLogEntry.objects.filter(action=AuditAction.REOPEN, object_type="scope3.Scope3Submission").last()
    assert entry.reason == "Steel amount was in the wrong currency."


def test_energy_submission_does_not_lock_scope3(fx, group, amounts):
    from submissions.models import EntitySubmission

    a = fx.entities["A"]
    EntitySubmission.objects.create(entity=a, theme="E1", period=group.periods.get(status="open"), status="submitted")
    assert not decide(fx.users["user_a"], Action.EDIT_ENTITY_DATA, a)
    assert decide(fx.users["user_a"], Action.EDIT_SCOPE3, a)


def test_every_change_to_an_amount_is_logged(fx, group, amounts):
    user, a = fx.users["user_a"], fx.entities["A"]
    line = amounts[0]
    services.save_line(user, a, spend_category=line.spend_category, amount="130000", currency="EUR", supplier_country="NLD", line=line)
    entry = AuditLogEntry.objects.filter(object_type="scope3.SpendLine", action=AuditAction.UPDATE).last()
    assert entry.old_value["amount"] == "125000.00" and entry.new_value["amount"] == "130000.00"
    services.delete_line(user, line)
    entry = AuditLogEntry.objects.filter(object_type="scope3.SpendLine", action=AuditAction.DELETE).last()
    assert entry.old_value["amount"] == "130000.00" and entry.actor == user
    assert AuditLogEntry.objects.filter(object_type="scope3.SpendLine", action=AuditAction.CREATE).count() == len(FIXTURE["lines"])


def test_rename_and_turn_off_are_logged(fx, group, short_list):
    sc = _category(group, "it_services")
    services.rename_spend_category(fx.users["admin"], sc, "IT and cloud services")
    services.set_spend_category_active(fx.users["admin"], sc, False)
    entries = list(AuditLogEntry.objects.filter(object_type="scope3.SpendCategory", action=AuditAction.UPDATE).order_by("id"))
    assert entries[-2].new_value["name"] == "IT and cloud services" and entries[-1].new_value["is_active"] is False
    sc.refresh_from_db()
    assert sc.sector_code == "54151A"


# Screens --------------------------------------------------------------------------------------------

def test_entity_page_shows_the_rules_and_own_amounts(fx, client_for, amounts):
    page = client_for(fx.users["user_a"]).get(reverse("scope3:entity", args=[fx.entities["A"].id])).content.decode()
    for key in ["scope3.rule.third_party", "scope3.rule.no_intercompany", "scope3.rule.no_vat"]:
        assert t(key) in page
    assert 'value="125.000,00"' in page and "61.000,00" not in page  # the grid shows amounts in the user's notation


def test_entity_can_add_and_edit_an_amount_on_screen(fx, client_for, group, short_list):
    client = client_for(fx.users["user_a"])
    a = fx.entities["A"]
    page = client.get(reverse("scope3:entity", args=[a.id])).content.decode()
    steel_row = f"n{_category(group, 'steel_iron').id}"
    assert f'name="c-{steel_row}" value="EUR"' in page and f'name="k-{steel_row}" value="NLD"' in page
    steel = _category(group, "steel_iron")
    data = {"spend_category": steel.id, "amount": "2.500,50", "currency": "EUR", "supplier_country": "NLD", "label": "measured"}
    assert client.post(reverse("scope3:line_add", args=[a.id]), data).status_code == 302
    line = SpendLine.objects.get(entity=a)
    assert line.amount == Decimal("2500.50") and line.entered_by == fx.users["user_a"]
    client.post(reverse("scope3:line_edit", args=[a.id, line.id]), {**data, "amount": "2600"})
    line.refresh_from_db()
    assert line.amount == Decimal("2600.00")


def test_manager_submits_on_screen_only_with_confirmation(fx, client_for, amounts):
    client = client_for(fx.users["manager_a"])
    a = fx.entities["A"]
    client.post(reverse("scope3:submit", args=[a.id]), {})
    assert not Scope3Submission.objects.filter(entity=a, status="submitted").exists()
    client.post(reverse("scope3:submit", args=[a.id]), {"third_party_confirmed": "on"})
    assert Scope3Submission.objects.get(entity=a).is_locked


def test_admin_manages_on_screen(fx, client_for, group, period, request_):  # noqa: F811
    client = client_for(fx.users["admin"])
    client.post(reverse("scope3:load_proposal", args=[group.id]))
    assert SpendCategory.objects.filter(group=group).count() == 32
    client.post(reverse("scope3:spend_category_add", args=[group.id]), {"name": "Bearings", "scope3_number": "1", "sector_code": "332991"})
    assert group.spend_categories.filter(name="Bearings", sector_code="332991").exists()
    client.post(reverse("scope3:category_status", args=[group.id, 15]), {"status": "not_relevant", "reason": "No investments."})
    assert services.status_of(period, 15) == "not_relevant"
    page = client.get(reverse("scope3:overview", args=[group.id])).content.decode()
    assert "Purchased goods and services" in page and "No investments." in page


def test_emissions_overview_shows_scope3(fx, client_for, run):
    page = client_for(fx.users["reviewer"]).get(reverse("calculations:overview", args=[fx.groups["northwind"].id])).content.decode()
    assert t("calc.col.scope3") in page and "370,933" in page and t("calc.scope3_title") in page
    page = client_for(fx.users["user_a"]).get(reverse("calculations:entity", args=[fx.entities["A"].id])).content.decode()
    for text in ["Steel and iron", "6,837400 CNY per USD", "Estimated (spend-based)", "purchaser price", "148,466"]:
        assert text in page, text
