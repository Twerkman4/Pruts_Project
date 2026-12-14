"""Scope 3 services (SPEC 6.2 and 6.3). Every change asks the central access policy and is written to the audit log."""

import json
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

import pycountry
from django.db import IntegrityError, transaction
from django.utils import timezone

from access.policy import Action, current_period, entered_for_entity_note, is_period_approved, require
from audit.models import AuditAction
from audit.services import record
from core import numbers
from core.texts import t
from factors.models import EeioLocation, EeioSector, ExchangeRate, FactorLibraryVersion, LibraryStatus

from .models import (
    EXCLUDED,
    NUMBERS,
    SPEND_BASED,
    CategoryStatus,
    LineLabel,
    Scope3Category,
    Scope3Submission,
    SpendCategory,
    SpendLine,
    SubmissionStatus,
)

CORNERSTONE = ("Cornerstone EEIO", "v1-2026 (Final Version)")
WTT = ("CO2emissiefactoren.nl (well-to-tank)", "2026 (downloaded 2026-12-09)")
PROPOSAL_FILE = Path(__file__).with_name("proposed_spend_categories.json")
MAX_AMOUNT = Decimal("999999999999999999.99")
TWO_PLACES = Decimal("0.01")


class Scope3Error(ValueError):
    """Raised with a language-file key."""


# Reference data ------------------------------------------------------------------------------------

def cornerstone():
    return FactorLibraryVersion.objects.filter(
        name=CORNERSTONE[0], version=CORNERSTONE[1], status=LibraryStatus.RELEASED
    ).first()


def selectable_sectors():
    """Sectors a spend category may use: in the released library, with factors, and not an energy or fuel sector."""
    return EeioSector.objects.filter(library_version=cornerstone(), has_factors=True, is_blocked=False)


def locations():
    return EeioLocation.objects.filter(library_version=cornerstone())


def currencies():
    return list(ExchangeRate.objects.filter(library_version=cornerstone()).values_list("currency", flat=True))


def default_country(entity):
    """ISO alpha-3 code of the entity's country, the default supplier country."""
    country = pycountry.countries.get(alpha_2=entity.country)
    return country.alpha_3 if country else ""


# Scope 3 categories --------------------------------------------------------------------------------

def default_status(number):
    return CategoryStatus.RELEVANT if number in SPEND_BASED or number == 3 else CategoryStatus.NOT_CALCULATED


def allowed_statuses(number):
    if number in SPEND_BASED or number == 3:
        return list(CategoryStatus.values)
    return [CategoryStatus.NOT_RELEVANT, CategoryStatus.NOT_CALCULATED]


def categories(period):
    """All 15 categories of the period. A category nobody changed yet shows its default status (not saved)."""
    saved = {c.number: c for c in Scope3Category.objects.filter(period=period).select_related("updated_by")}
    return [saved.get(n) or Scope3Category(period=period, number=n, status=default_status(n)) for n in NUMBERS]


def status_of(period, number):
    row = Scope3Category.objects.filter(period=period, number=number).first()
    return row.status if row else default_status(number)


def _category_snapshot(c):
    return {"number": c.number, "status": c.status, "reason": c.reason}


@transaction.atomic
def set_category_status(actor, period, number, status, reason=""):
    group = period.group
    require(actor, Action.MANAGE_SCOPE3, group, period)
    if period.status == "closed":
        raise Scope3Error("scope3.error.period_closed")
    if is_period_approved(period):
        raise Scope3Error("scope3.error.period_approved")
    if number not in NUMBERS or status not in allowed_statuses(number):
        raise Scope3Error("scope3.error.status_not_allowed")
    reason = (reason or "").strip()
    if status == CategoryStatus.NOT_RELEVANT and not reason:
        raise Scope3Error("scope3.error.reason_required")
    if status == CategoryStatus.NOT_RELEVANT and group.spend_categories.filter(scope3_number=number, is_active=True).exists():
        raise Scope3Error("scope3.error.active_spend_categories")
    row = Scope3Category.objects.select_for_update().filter(period=period, number=number).first()
    old = _category_snapshot(row) if row else {"number": number, "status": default_status(number), "reason": ""}
    row = row or Scope3Category(period=period, number=number)
    row.status, row.reason, row.updated_by, row.updated_at = status, reason, actor, timezone.now()
    row.save()
    record(AuditAction.UPDATE, actor=actor, obj=row, old=old, new=_category_snapshot(row))
    return row


# Spend categories (the group's short list) ---------------------------------------------------------

def _spend_snapshot(sc):
    return {"name": sc.name, "scope3_number": sc.scope3_number, "sector_code": sc.sector_code, "is_active": sc.is_active,
            "requires_description": sc.requires_description}


def _create_spend_category(actor, group, name, number, sector_code):
    name = (name or "").strip()
    if not name:
        raise Scope3Error("scope3.error.name_required")
    if number not in SPEND_BASED:
        raise Scope3Error("scope3.error.number_not_spend_based")
    sector = EeioSector.objects.filter(library_version=cornerstone(), code=sector_code).first()
    if sector is None or not sector.has_factors:
        raise Scope3Error("scope3.error.unknown_sector")
    if sector.is_blocked:
        raise Scope3Error("scope3.error.blocked_sector")
    if group.spend_categories.filter(name__iexact=name).exists():
        raise Scope3Error("scope3.error.name_taken")
    sc = SpendCategory.objects.create(group=group, name=name, scope3_number=number, sector_code=sector_code, created_by=actor)
    record(AuditAction.CREATE, actor=actor, obj=sc, new=_spend_snapshot(sc))
    return sc


@transaction.atomic
def add_spend_category(actor, group, name, number, sector_code):
    require(actor, Action.MANAGE_SCOPE3, group)
    return _create_spend_category(actor, group, name, number, sector_code)


@transaction.atomic
def load_proposed_list(actor, group):
    """Adds the proposed short list (owner-approved). Names that already exist are skipped. Returns the number added."""
    require(actor, Action.MANAGE_SCOPE3, group)
    proposal = json.loads(PROPOSAL_FILE.read_text(encoding="utf-8"))["categories"]
    added = 0
    for item in proposal:
        name = t(f"scope3.proposal.{item['key']}")
        if group.spend_categories.filter(name__iexact=name).exists():
            continue
        _create_spend_category(actor, group, name, item["scope3"], item["sector"])
        added += 1
    return added


@transaction.atomic
def rename_spend_category(actor, spend_category, name):
    require(actor, Action.MANAGE_SCOPE3, spend_category.group)
    name = (name or "").strip()
    if not name:
        raise Scope3Error("scope3.error.name_required")
    if spend_category.group.spend_categories.filter(name__iexact=name).exclude(pk=spend_category.pk).exists():
        raise Scope3Error("scope3.error.name_taken")
    old = _spend_snapshot(spend_category)
    spend_category.name = name
    spend_category.save(update_fields=["name"])
    record(AuditAction.UPDATE, actor=actor, obj=spend_category, old=old, new=_spend_snapshot(spend_category))
    return spend_category


@transaction.atomic
def set_spend_category_active(actor, spend_category, active):
    require(actor, Action.MANAGE_SCOPE3, spend_category.group)
    if active:
        period = current_period(spend_category.group)
        if period and status_of(period, spend_category.scope3_number) == CategoryStatus.NOT_RELEVANT:
            raise Scope3Error("scope3.error.category_not_relevant")
    old = _spend_snapshot(spend_category)
    spend_category.is_active = bool(active)
    spend_category.save(update_fields=["is_active"])
    record(AuditAction.UPDATE, actor=actor, obj=spend_category, old=old, new=_spend_snapshot(spend_category))
    return spend_category


@transaction.atomic
def set_requires_description(actor, spend_category, required):
    """Mark a rest category ("other"): an amount in it needs a description (step 34)."""
    require(actor, Action.MANAGE_SCOPE3, spend_category.group)
    old = _spend_snapshot(spend_category)
    spend_category.requires_description = bool(required)
    spend_category.save(update_fields=["requires_description"])
    record(AuditAction.UPDATE, actor=actor, obj=spend_category, old=old, new=_spend_snapshot(spend_category))
    return spend_category


def other_shares(lines):
    """Per currency: the total, the amount in categories that require a description, and that share in % (exact
    decimals, half up to 0.1). Only amounts in the same currency are added up; no conversion."""
    out = {}
    for line in lines:
        total, other = out.get(line.currency, (Decimal(0), Decimal(0)))
        total += line.amount
        if line.spend_category.requires_description:
            other += line.amount
        out[line.currency] = (total, other)
    return [
        {"currency": c, "total": total, "other": other,
         "share": (other / total * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP) if total else None}
        for c, (total, other) in sorted(out.items())
    ]


# Amounts (entity) ----------------------------------------------------------------------------------

def _line_snapshot(line):
    return {
        "spend_category": line.spend_category_id,
        "amount": str(Decimal(line.amount).quantize(TWO_PLACES)),
        "currency": line.currency,
        "supplier_country": line.supplier_country,
        "description": line.description,
        "label": line.label,
        "reason": line.reason,
    }


def parse_amount(value):
    try:
        amount = numbers.parse(value)  # in the notation of the user (SPEC 5.7)
    except (numbers.NumberFormatError, InvalidOperation, AttributeError):
        raise Scope3Error("scope3.error.amount") from None
    if amount is None:
        raise Scope3Error("scope3.error.amount")
    if not amount.is_finite() or amount <= 0 or amount > MAX_AMOUNT or amount != amount.quantize(TWO_PLACES):
        raise Scope3Error("scope3.error.amount")
    return amount.quantize(TWO_PLACES)


def _check_open(entity, period):
    from datarequests.services import request_for

    if period is None or request_for(period) is None:
        raise Scope3Error("scope3.error.no_data_request")


@transaction.atomic
def save_line(actor, entity, *, spend_category, amount, currency, supplier_country, description="",
              label=LineLabel.MEASURED, reason="", line=None, period=None):
    period = period or current_period(entity.group)
    require(actor, Action.EDIT_SCOPE3, entity, period)
    _check_open(entity, period)
    if line is not None and (line.entity_id != entity.id or line.period_id != period.id):
        raise Scope3Error("scope3.error.wrong_entity")
    if spend_category.group_id != entity.group_id or not spend_category.is_active:
        raise Scope3Error("scope3.error.spend_category")
    number = parse_amount(amount)
    currency = (currency or "").strip().upper()
    if currency not in currencies():
        raise Scope3Error("scope3.error.currency")
    supplier_country = (supplier_country or "").strip().upper()
    if not locations().filter(code=supplier_country).exists():
        raise Scope3Error("scope3.error.country")
    if label not in LineLabel.values:
        raise Scope3Error("scope3.error.label")
    reason = (reason or "").strip()
    if label == LineLabel.ESTIMATED and not reason:
        raise Scope3Error("scope3.error.reason_required")
    if spend_category.requires_description and not (description or "").strip():
        raise Scope3Error("scope3.error.description_required")
    old = _line_snapshot(line) if line else None
    line = line or SpendLine(entity=entity, period=period)
    line.spend_category = spend_category
    line.amount, line.currency, line.supplier_country = number, currency, supplier_country
    line.description, line.label, line.reason = (description or "").strip()[:300], label, reason
    line.entered_by = actor
    line.save()
    record(AuditAction.UPDATE if old else AuditAction.CREATE, actor=actor, obj=line, old=old, new=_line_snapshot(line),
           reason=entered_for_entity_note(actor, entity))
    return line


@transaction.atomic
def delete_line(actor, line):
    require(actor, Action.EDIT_SCOPE3, line.entity, line.period)
    old = _line_snapshot(line)
    record(AuditAction.DELETE, actor=actor, obj=line, old=old, reason=entered_for_entity_note(actor, line.entity))
    line.delete()


def lines(entity, period):
    return SpendLine.objects.filter(entity=entity, period=period).select_related("spend_category", "entered_by")


# Submission ----------------------------------------------------------------------------------------

def get_submission(entity, period):
    return Scope3Submission.objects.filter(entity=entity, period=period).first() or Scope3Submission(entity=entity, period=period)


@transaction.atomic
def submit(actor, entity, third_party_confirmed, period=None):
    period = period or current_period(entity.group)
    require(actor, Action.SUBMIT_SCOPE3, entity, period)
    _check_open(entity, period)
    if not third_party_confirmed:
        raise Scope3Error("scope3.error.confirm_third_party")
    if not SpendLine.objects.filter(entity=entity, period=period).exists():
        raise Scope3Error("scope3.error.no_lines")
    try:
        submission, _ = Scope3Submission.objects.select_for_update().get_or_create(entity=entity, period=period)
    except IntegrityError:  # pragma: no cover - two submits at the same moment
        submission = Scope3Submission.objects.select_for_update().get(entity=entity, period=period)
    old = {"status": submission.status, "third_party_confirmed": submission.third_party_confirmed}
    submission.status = SubmissionStatus.SUBMITTED
    submission.third_party_confirmed = True
    submission.submitted_by = actor
    submission.submitted_at = timezone.now()
    submission.save()
    record(AuditAction.SUBMIT, actor=actor, obj=submission, old=old,
           new={"status": submission.status, "third_party_confirmed": True})
    return submission


@transaction.atomic
def reopen(actor, entity, reason, period=None):
    reason = (reason or "").strip()
    if not reason:
        raise Scope3Error("submission.error.reason_required")
    period = period or current_period(entity.group)
    require(actor, Action.REOPEN_SCOPE3, entity, period)
    submission = Scope3Submission.objects.select_for_update().get(entity=entity, period=period)
    old = {"status": submission.status, "third_party_confirmed": submission.third_party_confirmed}
    submission.status = SubmissionStatus.IN_PROGRESS
    submission.third_party_confirmed = False
    submission.reopened_by, submission.reopened_at, submission.reopen_reason = actor, timezone.now(), reason
    submission.save()
    record(AuditAction.REOPEN, actor=actor, obj=submission, old=old,
           new={"status": submission.status, "third_party_confirmed": False}, reason=reason)
    from review.services import reset_after_reopen

    reset_after_reopen(actor, entity, period, reason)
    return submission
