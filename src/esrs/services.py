"""Datapoint overview and phase-in choices (SPEC 5.6, step 12). Every change checks access and writes the audit log."""

from django.db import transaction

from access.policy import Action, is_period_approved, require
from audit.models import AuditAction
from audit.services import record

from . import catalogue
from .models import PhaseInChoice


class PhaseInError(ValueError):
    """Raised with a language-file key."""


def omitted_ids(period) -> set[str]:
    """Datapoints the group admin left out for this period because of a phase-in."""
    if period is None:
        return set()
    return set(PhaseInChoice.objects.filter(period=period, omitted=True).values_list("datapoint_id", flat=True))


def _topic_locked(period, topic):
    from disclosures.models import DisclosureSection, SectionStatus

    return DisclosureSection.objects.filter(period=period, topic_code=topic, status=SectionStatus.APPROVED).exists()


@transaction.atomic
def set_omitted(actor, period, datapoint_id, omitted, reason=""):
    require(actor, Action.MANAGE_PHASE_IN, period.group, period)
    try:
        datapoint = catalogue.load().datapoint(datapoint_id)
    except KeyError:
        raise PhaseInError("phase_in.error.unknown") from None
    if not datapoint["phase_in"]:
        raise PhaseInError("phase_in.error.no_phase_in")
    reason = (reason or "").strip()
    if omitted and not reason:
        raise PhaseInError("phase_in.error.reason_required")
    if is_period_approved(period):
        raise PhaseInError("phase_in.error.period_approved")
    if _topic_locked(period, datapoint["topic"]):
        raise PhaseInError("phase_in.error.topic_approved")
    choice = PhaseInChoice.objects.select_for_update().filter(period=period, datapoint_id=datapoint_id).first()
    old = {"omitted": choice.omitted, "reason": choice.reason} if choice else {"omitted": False, "reason": ""}
    if choice is None:
        choice = PhaseInChoice(period=period, datapoint_id=datapoint_id)
    choice.omitted, choice.reason, choice.changed_by = omitted, reason if omitted else "", actor
    choice.save()
    record(AuditAction.UPDATE, actor=actor, obj=choice, old=old, new={"omitted": choice.omitted, "reason": choice.reason}, reason=reason)
    return choice


def overview(period, topic_code=None):
    """Per topic and disclosure requirement: every datapoint, where the tool asks for it, and its phase-in choice."""
    cat = catalogue.load()
    choices = {c.datapoint_id: c for c in PhaseInChoice.objects.filter(period=period)} if period else {}
    topics = []
    for topic in cat.topics:
        if topic_code and topic["code"] != topic_code:
            continue
        drs = []
        for dr in topic["disclosure_requirements"]:
            rows = []
            for d in cat.datapoints:
                if d["topic"] != topic["code"] or d["dr"] != dr["code"]:
                    continue
                choice = choices.get(d["id"])
                rows.append({"dp": d, "where": catalogue.where_in_tool(d["id"]), "choice": choice,
                             "omitted": bool(choice and choice.omitted)})
            drs.append({**dr, "rows": rows})
        rows = [r for dr in drs for r in dr["rows"]]
        topics.append({
            **topic,
            "drs": drs,
            "total": len(rows),
            "in_tool": sum(1 for r in rows if r["where"]),
            "with_phase_in": sum(1 for r in rows if r["dp"]["phase_in"]),
            "omitted": sum(1 for r in rows if r["omitted"]),
        })
    return topics
