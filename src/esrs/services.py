"""Datapoint overview and phase-in choices (SPEC 5.6, step 12). Every change checks access and writes the audit log."""

from decimal import Decimal, InvalidOperation

from django.db import transaction

from access.policy import Action, is_period_approved, require
from audit.models import AuditAction
from audit.services import record
from core import numbers

from . import catalogue
from .models import DatapointAnswer, PhaseInChoice, PhaseInColumn


class EsrsError(ValueError):
    """Raised with a language-file key."""


PhaseInError = EsrsError


def omitted_ids(period) -> set[str]:
    """Datapoints the group admin left out for this period because of a phase-in."""
    if period is None:
        return set()
    return set(PhaseInChoice.objects.filter(period=period, omitted=True).values_list("datapoint_id", flat=True))


COLUMNS = ("wave_one_large", "wave_one_other", "other_undertakings")


def group_column(period) -> str:
    """The phase-in column that applies to the group in this period (step 29), or "" when not chosen yet."""
    if period is None:
        return ""
    return PhaseInColumn.objects.filter(period=period).values_list("category", flat=True).first() or ""


def in_column(datapoint, column) -> bool:
    """True when the datapoint has a phase-in in the given column."""
    return bool(column and datapoint.get("phase_in", {}).get(column))


@transaction.atomic
def set_group_column(actor, period, category):
    """The group admin chooses the phase-in column of the group for a period (owner decision, 11 December 2026).
    Choices already made stay; those outside the new column are shown and block approval (mismatched_omissions)."""
    require(actor, Action.MANAGE_PHASE_IN, period.group, period)
    if category not in COLUMNS:
        raise PhaseInError("phase_in.error.unknown_column")
    if is_period_approved(period):
        raise PhaseInError("phase_in.error.period_approved")
    if not dma_approved(period):  # the DMA comes first, then the phase-in (step 52)
        raise PhaseInError("phase_in.error.dma_not_approved")
    row = PhaseInColumn.objects.select_for_update().filter(period=period).first()
    old = {"category": row.category if row else ""}
    if row is None:
        row = PhaseInColumn(period=period)
    if old["category"] == category:
        return row
    row.category, row.changed_by = category, actor
    row.save()
    record(AuditAction.UPDATE if old["category"] else AuditAction.CREATE, actor=actor, obj=row, old=old, new={"category": category})
    return row


def dma_approved(period) -> bool:
    from materiality.models import AssessmentStatus, MaterialityAssessment

    return period is not None and MaterialityAssessment.objects.filter(period=period, status=AssessmentStatus.APPROVED).exists()


def topic_is_material(period, topic_code) -> bool:
    """ESRS 2 always applies; another topic only when it is material in the approved DMA (step 52)."""
    from disclosures.services import topic_status
    from disclosures.structure import GENERAL

    return topic_code == GENERAL or topic_status(period, topic_code).material


def mismatched_omissions(period, topic_code=None) -> list[str]:
    """Datapoints left out for this period that have no phase-in in the group's column (or no column is chosen).
    They block the approval of their topic until they are reported again (step 29)."""
    column = group_column(period)
    cat = catalogue.load()
    out = []
    for datapoint_id in sorted(omitted_ids(period)):
        try:
            d = cat.datapoint(datapoint_id)
        except KeyError:
            continue
        if (topic_code is None or d["topic"] == topic_code) and not in_column(d, column):
            out.append(datapoint_id)
    return out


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
    if omitted:  # only in the group's own phase-in column (step 29); reporting again is always possible
        if not dma_approved(period):  # first the DMA, then the phase-in (step 52)
            raise PhaseInError("phase_in.error.dma_not_approved")
        if not topic_is_material(period, datapoint["topic"]):
            raise PhaseInError("phase_in.error.topic_not_material")
        column = group_column(period)
        if not column:
            raise PhaseInError("phase_in.error.no_column")
        if not in_column(datapoint, column):
            raise PhaseInError("phase_in.error.not_in_column")
    choice = PhaseInChoice.objects.select_for_update().filter(period=period, datapoint_id=datapoint_id).first()
    old = {"omitted": choice.omitted, "reason": choice.reason} if choice else {"omitted": False, "reason": ""}
    if choice is None:
        choice = PhaseInChoice(period=period, datapoint_id=datapoint_id)
    choice.omitted, choice.reason, choice.changed_by = omitted, reason if omitted else "", actor
    choice.save()
    record(AuditAction.UPDATE, actor=actor, obj=choice, old=old, new={"omitted": choice.omitted, "reason": choice.reason}, reason=reason)
    return choice


# Topics that the group may leave out as a whole in its first years (plan "Plan S1 tot en met S4", ESRS 1 paragraph
# 127 (a)). Other topics are left out datapoint by datapoint.
WHOLE_TOPIC_PHASE_IN = ("S2", "S3", "S4")


@transaction.atomic
def set_topic_omitted(actor, period, topic_code, omitted, reason=""):
    """Leave out (or report again) every datapoint with a phase-in of one topic, with one reason (S2 to S4: ESRS 1
    paragraph 127 (a), step 27c). Each datapoint gets its own choice and log entry, as with set_omitted."""
    if topic_code not in WHOLE_TOPIC_PHASE_IN:
        raise PhaseInError("phase_in.error.no_topic_phase_in")
    if omitted:  # the datapoints with a phase-in in the group's column (step 29)
        column = group_column(period)
        if not column:
            raise PhaseInError("phase_in.error.no_column")
        ids = [d["id"] for d in catalogue.load().datapoints if d["topic"] == topic_code and in_column(d, column)]
    else:  # report again every datapoint of the topic that is left out
        ids = [d["id"] for d in catalogue.load().datapoints if d["topic"] == topic_code and d["phase_in"]]
    return [set_omitted(actor, period, datapoint_id, omitted, reason) for datapoint_id in ids]


def topic_fully_omitted(period, topic_code) -> bool:
    """True when every datapoint of the topic is left out because of a phase-in."""
    ids = {d["id"] for d in catalogue.load().datapoints if d["topic"] == topic_code}
    return bool(ids) and ids <= omitted_ids(period)


def overview(period, topic_code=None):
    """Per topic and disclosure requirement: every datapoint, where the tool asks for it, and its phase-in choice."""
    cat = catalogue.load()
    choices = {c.datapoint_id: c for c in PhaseInChoice.objects.filter(period=period)} if period else {}
    column = group_column(period)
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
                omitted = bool(choice and choice.omitted)
                rows.append({"dp": d, "where": catalogue.where_in_tool(d["id"]), "choice": choice, "omitted": omitted,
                             "phase_in": {column: d["phase_in"][column]} if in_column(d, column) else ({} if column else d["phase_in"]),
                             "can_omit": in_column(d, column), "mismatched": omitted and not in_column(d, column)})
            drs.append({**dr, "rows": rows})
        rows = [r for dr in drs for r in dr["rows"]]
        topics.append({
            **topic,
            "drs": drs,
            "total": len(rows),
            "in_tool": sum(1 for r in rows if r["where"]),
            "with_phase_in": sum(1 for r in rows if r["phase_in"]),
            "mismatched": sum(1 for r in rows if r["mismatched"]),
            "omitted": sum(1 for r in rows if r["omitted"]),
        })
    return topics


# Group answers (datapoints without a screen of their own) -------------------------------------------------------------------

MAX_VALUE = Decimal("99999999999999")


def group_asked(topic_code):
    """The datapoints of a topic that the group answers on the topic's answer page, in catalogue order."""
    return [d for d in catalogue.load().datapoints if d["topic"] == topic_code and d["id"] in catalogue.GROUP_ASKED]


def _parse(value, unit):
    if value is None or str(value).strip() == "":
        raise EsrsError("group_answer.error.value_required")
    if isinstance(value, float):
        raise EsrsError("group_answer.error.value_number")  # exact decimals only
    try:
        number = numbers.parse(value)  # in the notation of the user (SPEC 5.7)
    except (numbers.NumberFormatError, InvalidOperation, ValueError):
        raise EsrsError("group_answer.error.value_number") from None
    if not number.is_finite() or number < 0 or number > MAX_VALUE or number.as_tuple().exponent < -4:
        raise EsrsError("group_answer.error.value_number")
    if unit == "percent" and number > 100:
        raise EsrsError("group_answer.error.percent")
    if unit in ("count", "year") and number != number.to_integral():
        raise EsrsError("group_answer.error.whole_number")
    return number


def _snapshot(a):
    return {"text": a.text, "value": None if a.value is None else str(Decimal(a.value).quantize(Decimal("0.0001"))), "not_applicable": a.not_applicable, "reason": a.reason}


@transaction.atomic
def save_group_answer(actor, period, datapoint_id, part="", *, text="", value=None, not_applicable=False, reason=""):
    require(actor, Action.EDIT_DISCLOSURE, period.group, period)
    if datapoint_id not in catalogue.GROUP_ASKED:
        raise EsrsError("group_answer.error.not_asked")
    kind, unit, parts = catalogue.ask_of(catalogue.load().datapoint(datapoint_id))
    if part not in parts:
        raise EsrsError("group_answer.error.part")
    if is_period_approved(period):
        raise PhaseInError("phase_in.error.period_approved")
    text, reason = (text or "").strip(), (reason or "").strip()
    number = None
    if not_applicable:
        if not reason:
            raise EsrsError("group_answer.error.reason_required")
        text = ""
    else:
        reason = ""
        if kind in ("number", "number_text"):
            number = _parse(value, unit)
        if kind == "text" and not text:
            raise EsrsError("group_answer.error.text_required")
    answer = DatapointAnswer.objects.select_for_update().filter(period=period, datapoint_id=datapoint_id, part=part).first()
    old = _snapshot(answer) if answer else None
    if answer is None:
        answer = DatapointAnswer(period=period, datapoint_id=datapoint_id, part=part)
    answer.text, answer.value, answer.not_applicable, answer.reason, answer.updated_by = text, number, not_applicable, reason, actor
    answer.save()
    new = _snapshot(answer)
    if old != new:
        record(AuditAction.UPDATE if old else AuditAction.CREATE, actor=actor, obj=answer, old=old, new=new)
    return answer


def group_problems(period, topic_code):
    """Group-asked datapoints of the topic that are not answered yet (left-out phase-ins excepted): list of labels."""
    answers = {(a.datapoint_id, a.part): a for a in DatapointAnswer.objects.filter(period=period)}
    omitted = omitted_ids(period)
    out = []
    for d in group_asked(topic_code):
        if d["id"] in omitted:
            continue
        _, _, parts = catalogue.ask_of(d)
        for part in parts:
            if (d["id"], part) not in answers:
                out.append(d["id"] + (f" ({part})" if part else ""))
    return out


def group_content(period, topic_code):
    ids = {d["id"] for d in group_asked(topic_code)}
    return [{"datapoint_id": a.datapoint_id, "part": a.part, **_snapshot(a)}
            for a in DatapointAnswer.objects.filter(period=period, datapoint_id__in=ids)]
