"""Calm top bar, My settings, Save and close, approval on click (step 51, SPEC section 8)."""

import re
from pathlib import Path

import pytest
from django.urls import reverse
from django_otp.plugins.otp_static.models import StaticToken

from accounts import services as account_services
from audit.models import AuditAction, AuditLogEntry
from core.texts import t
from disclosures import services as disclosure_services
from materiality import services as dma_services
from tests.conftest import logged_in_client

TEMPLATES = Path(__file__).resolve().parent.parent / "src" / "templates"


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


def _approved_dma(fx, group, period, material=("E1.1", "E5.1", "E5.2")):
    admin = fx.users["admin"]
    dma = dma_services.start_assessment(admin, group, period)
    for item in dma.items.select_related("sub_topic"):
        dma_services.assess_item(admin, item, 4 if item.code in material else 1, 1, "Workshop, 12 Nov 2026.")
    dma_services.approve(admin, dma)
    return dma


# Validation in English ------------------------------------------------------------------------------------------------


def test_every_form_in_the_templates_switches_off_browser_validation():
    """The browser shows its own messages in the language of the browser (for example Dutch). The server checks."""
    missing = []
    for path in TEMPLATES.rglob("*.html"):
        for tag in re.findall(r"<form\b[^>]*>", path.read_text(encoding="utf-8")):
            if "novalidate" not in tag:
                missing.append(f"{path.relative_to(TEMPLATES)}: {tag}")
    assert missing == []


def test_a_missing_justification_gives_an_english_message_from_the_server(fx, group, period):
    admin = logged_in_client(fx.users["admin"])
    dma = dma_services.start_assessment(fx.users["admin"], group, period)
    item = dma.items.first()
    response = admin.post(reverse("materiality:item_detail", args=[group.id, item.id]),
                          {"impact_score": "3", "financial_score": "2", "justification": "", "_after": "stay"})
    assert response.status_code == 200
    assert "This field is required." in response.content.decode()


# Top bar and My settings ----------------------------------------------------------------------------------------------


def test_the_top_bar_has_one_context_block_and_menus_without_apply_buttons(fx):
    page = logged_in_client(fx.users["admin"]).get(reverse("core:home")).content.decode()
    header = page[page.index('<header class="topbar">'):page.index("</header>")]
    assert 'class="context"' in header and 'data-autosubmit' in header
    assert reverse("accounts:settings") in header and reverse("accounts:tour") in header
    assert t("nav.logout") in header
    # Apply only as a fallback without JavaScript.
    assert header.count("<noscript>") == 2
    assert t("account.number_format_apply") not in re.sub(r"<noscript>.*?</noscript>", "", header, flags=re.S)


@pytest.mark.parametrize("role", ["admin", "reviewer", "auditor", "manager_a", "user_a"])
def test_my_settings_opens_for_every_role(fx, role):
    user = fx.users[role]
    page = logged_in_client(user).get(reverse("accounts:settings"))
    assert page.status_code == 200
    text = page.content.decode()
    assert user.email in text and t("settings.security") in text and t("settings.codes_renew") in text


def test_entities_in_the_menu_is_only_offered_to_group_roles(fx):
    assert t("settings.entities_menu") in logged_in_client(fx.users["admin"]).get(reverse("accounts:settings")).content.decode()
    assert t("settings.entities_menu") not in logged_in_client(fx.users["user_a"]).get(reverse("accounts:settings")).content.decode()


def test_new_recovery_codes_need_the_current_password(fx):
    user = fx.users["user_a"]
    client = logged_in_client(user)
    before = set(StaticToken.objects.filter(device__user=user).values_list("token", flat=True))
    response = client.post(reverse("accounts:recovery_codes"), {"current_password": "wrong"})
    assert response.status_code == 302 and response.url == reverse("accounts:settings")
    assert set(StaticToken.objects.filter(device__user=user).values_list("token", flat=True)) == before


def test_new_recovery_codes_replace_the_old_codes_and_are_logged(fx):
    user = fx.users["user_a"]
    before = set(StaticToken.objects.filter(device__user=user).values_list("token", flat=True))
    response = logged_in_client(user).post(reverse("accounts:recovery_codes"), {"current_password": fx.password})
    assert response.status_code == 200
    after = set(StaticToken.objects.filter(device__user=user).values_list("token", flat=True))
    assert len(after) == account_services.RECOVERY_CODE_COUNT and not after & before
    assert all(code in response.content.decode() for code in after)
    entry = AuditLogEntry.objects.filter(action=AuditAction.UPDATE, object_id=str(user.pk)).latest("id")
    assert entry.new_value == {"recovery_codes": "renewed"} and entry.actor_id == user.pk


def test_password_change_from_my_settings_returns_to_my_settings(fx):
    user = fx.users["user_a"]
    client = logged_in_client(user)
    url = reverse("accounts:password_change") + "?from=settings"
    assert t("password_change.title_settings") in client.get(url).content.decode()
    new = "A-new-and-long-password-2026"
    response = client.post(url, {"current_password": fx.password, "new_password": new, "repeat_password": new})
    assert response.status_code == 302 and response.url == reverse("accounts:settings")
    user.refresh_from_db()
    assert user.check_password(new)


# Save and Save and close ----------------------------------------------------------------------------------------------


def _entity_post(fx, entity, **extra):
    return {"name": entity.name, "country": entity.country, "local_currency": entity.local_currency,
            "legal_identifier": entity.legal_identifier, "unit": "", "is_active": "on", **extra}


def test_save_stays_and_save_and_close_goes_back_to_the_list(fx, group):
    entity = fx.entities["A"]
    admin = logged_in_client(fx.users["admin"])
    url = reverse("tenancy:entity_edit", args=[group.id, entity.id])
    stay = admin.post(url, _entity_post(fx, entity, _after="stay"))
    assert stay.status_code == 302 and stay.url == url
    close = admin.post(url, _entity_post(fx, entity, name="Renamed GmbH", _after="close"))
    assert close.status_code == 302 and close.url == reverse("tenancy:entity_list", args=[group.id])
    entity.refresh_from_db()
    assert entity.name == "Renamed GmbH"


def test_edit_screens_show_save_and_save_and_close(fx, group, period):
    admin = logged_in_client(fx.users["admin"])
    dma = dma_services.start_assessment(fx.users["admin"], group, period)
    for url in [
        reverse("tenancy:entity_edit", args=[group.id, fx.entities["A"].id]),
        reverse("administration:group_settings", args=[group.id]),
        reverse("materiality:item_detail", args=[group.id, dma.items.first().id]),
    ]:
        page = admin.get(url).content.decode()
        assert t("action.save_close") in page and 'name="_after" value="close"' in page, url
        assert "data-warn-unsaved" in page, url


def test_dma_item_save_and_close_goes_back_to_the_assessment(fx, group, period):
    dma = dma_services.start_assessment(fx.users["admin"], group, period)
    item = dma.items.first()
    response = logged_in_client(fx.users["admin"]).post(
        reverse("materiality:item_detail", args=[group.id, item.id]),
        {"impact_score": "3", "financial_score": "2", "justification": "Workshop.", "_after": "close"})
    assert response.status_code == 302
    assert response.url == f"{reverse('materiality:overview', args=[group.id])}?period={period.id}"


# Entity form: drop-down lists -----------------------------------------------------------------------------------------


def test_country_and_currency_are_drop_down_lists_and_unknown_codes_are_refused(fx, group):
    entity = fx.entities["A"]
    admin = logged_in_client(fx.users["admin"])
    url = reverse("tenancy:entity_edit", args=[group.id, entity.id])
    page = admin.get(url).content.decode()
    assert '<select name="country"' in page and '<select name="local_currency"' in page
    assert "Netherlands (NL)" in page and "EUR – Euro" in page
    response = admin.post(url, _entity_post(fx, entity, country="XX", _after="stay"))
    assert response.status_code == 200
    entity.refresh_from_db()
    assert entity.country != "XX"


# Topic page: one row per disclosure requirement -----------------------------------------------------------------------


def test_e5_shows_each_disclosure_requirement_once(fx, group, period):
    _approved_dma(fx, group, period)
    disclosure_services.start_section(fx.users["admin"], group, period, topic="E5")
    page = logged_in_client(fx.users["admin"]).get(
        reverse("disclosures:overview", args=[group.id, "E5"]) + f"?period={period.id}").content.decode()
    table = page[page.index('<table class="parts">'):]
    table = table[:table.index("</table>")]
    codes = re.findall(r"<tr><td>(E5-\d+)</td>", table)
    assert codes == sorted(set(codes), key=lambda c: int(c.split("-")[1]))
    assert codes.count("E5-5") == 1 and codes.count("E5-1") == 1
    assert t("products.title") in table and t("disclosures.part.narrative") in table
    assert "climate" not in page.lower().split("<main")[1].split(t("disclosures.title.E5").lower())[-1].replace("climate change", "")


# Approval: open points only after a click -----------------------------------------------------------------------------


def test_topic_page_shows_open_points_before_approve_and_after_a_forced_post(fx, group, period):
    """Step 62 replaces the step 51 rule for disclosures: the list shows before the click, and Approve is off."""
    _approved_dma(fx, group, period)
    disclosure_services.start_section(fx.users["admin"], group, period, topic="E5")
    admin = logged_in_client(fx.users["admin"])
    overview = reverse("disclosures:overview", args=[group.id, "E5"]) + f"?period={period.id}"
    before = admin.get(overview).content.decode()
    assert t("disclosures.problems_title") in before
    assert t("approval.blocked") in before and " disabled " in before
    response = admin.post(reverse("disclosures:approve", args=[group.id, "E5", period.id]))
    assert response.status_code == 302 and "check=1" in response.url
    after = admin.get(response.url).content.decode()
    assert t("disclosures.problems_title") in after and t("approval.go_to") in after
    assert t("disclosures.problem.no_policies") in after
    assert reverse("disclosures:items", args=[group.id, "E5", period.id, "policies"]) in after


def test_dma_approval_lists_what_is_missing_per_sub_topic_after_a_click(fx, group, period):
    dma = dma_services.start_assessment(fx.users["admin"], group, period)
    item = dma.items.select_related("sub_topic").first()
    admin = logged_in_client(fx.users["admin"])
    assert t("dma.problems_title") not in admin.get(reverse("materiality:overview", args=[group.id])).content.decode()
    response = admin.post(reverse("materiality:approve", args=[group.id, period.id]))
    assert "check=1" in response.url
    page = admin.get(response.url).content.decode()
    assert t("dma.problems_title") in page and t("dma.missing.justification") in page
    assert reverse("materiality:item_detail", args=[group.id, item.id]) in page


def test_period_approval_lists_open_points_only_after_a_click(fx, group, period):
    admin = logged_in_client(fx.users["admin"])
    page = admin.get(reverse("review:group", args=[group.id])).content.decode()
    assert t("review.problems_title") not in page
    response = admin.post(reverse("review:approve", args=[group.id]))
    assert "check=1" in response.url
    assert t("review.problems_title") in admin.get(response.url).content.decode()
