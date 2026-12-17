"""Data request linked to the DMA (SPEC 5.3). Every change checks access and writes the audit log."""

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from access.policy import Action, current_period, entered_for_entity_note, require
from audit.models import AuditAction
from audit.services import lock_chain, record
from core import numbers

from .kinds import is_from_group_list
from .kinds import keys_of as kind_keys_of
from .keys import current_key
from .models import (
    Answer,
    AnswerLabel,
    AnswerType,
    CatalogueStatus,
    DataRequest,
    Level,
    Question,
    QuestionCatalogue,
    RequestedQuestion,
    Site,
    SiteType,
    UnitSchedule,
)

NACE_PATTERN = re.compile(r"^[A-U]?\d{2}(\.\d{1,2})?$")
# Text questions that ask for a country as an ISO 3166 alpha-2 code (step 57: country of the guarantees of origin).
COUNTRY_QUESTIONS = {"E1_12"}


def is_country_code(text):
    import pycountry

    return len(text) == 2 and pycountry.countries.get(alpha_2=text) is not None
MAX_VALUE = Decimal("99999999999999")
# Units that count people or cases: only whole numbers (step 27).
WHOLE_NUMBER_UNITS = {"persons", "cases", "days", "invoices"}  # counts (S1, steps 27 and 27b; G1, step 28b)



def theme_of(question) -> str:
    """The theme of a question for the submission per theme (step 32): its topic, as in the input grid."""
    from .grid import topic_of

    return topic_of(question)

class DataRequestError(ValueError):
    """Raised with a language-file key."""


# Which questions ----------------------------------------------------------------------------------

def required_reasons(question: Question, material_codes) -> list[str]:
    """Why a question is required: ['always'], the material linked sub-topics, or [] when not required."""
    if question.always_required:
        return ["always"]
    material = set(material_codes)
    return [code for code in question.sub_topic_codes if code in material]


def material_codes_of(assessment) -> list[str]:
    record_ = assessment.approval_record or {}
    return sorted(r["code"] for r in record_.get("results", []) if r.get("material"))


def scopes_of(assessment) -> dict:
    """Per material sub-topic: the 'applies to' choice stored with the DMA approval. Missing = all entities."""
    record_ = assessment.approval_record or {}
    return {r["code"]: r.get("scope", {"all": True}) for r in record_.get("results", []) if r.get("material")}


def codes_for_entity(request, entity) -> set[str]:
    """The material sub-topics of the request that apply to this entity (SPEC 5.2 and 5.3)."""
    from materiality.services import scope_covers

    return {code for code in request.material_sub_topics if scope_covers(request.group_id, request.scopes.get(code), entity)}


def applies_to_entity(requested_question, codes) -> bool:
    """A question applies when it is always needed, or one of its reasons is a sub-topic that applies."""
    reasons = requested_question.reason_codes
    return "always" in reasons or bool(set(reasons) & codes)


def current_catalogue():
    return QuestionCatalogue.objects.filter(status=CatalogueStatus.RELEASED).order_by("-id").first()


def _approved_assessment(period):
    from materiality.models import MaterialityAssessment

    assessment = MaterialityAssessment.objects.filter(period=period, unit__isnull=True, entity__isnull=True).first()
    if assessment is None or not assessment.is_approved:
        raise DataRequestError("datarequest.error.dma_not_approved")
    return assessment


@transaction.atomic
def start_request(actor, group, period, deadline):
    require(actor, Action.MANAGE_DATA_REQUEST, group)
    if period.group_id != group.id:
        raise DataRequestError("datarequest.error.period_other_group")
    if DataRequest.objects.filter(period=period).exists():
        raise DataRequestError("datarequest.error.already_started")
    if deadline is None:
        raise DataRequestError("datarequest.error.deadline_required")
    assessment = _approved_assessment(period)
    catalogue = current_catalogue()
    codes = material_codes_of(assessment)
    request = DataRequest.objects.create(
        group=group,
        period=period,
        catalogue=catalogue,
        assessment=assessment,
        material_sub_topics=codes,
        scopes=scopes_of(assessment),
        based_on_approval_at=assessment.approved_at,
        deadline=deadline,
        created_by=actor,
    )
    added = []
    for question in catalogue.questions.all():
        reasons = required_reasons(question, codes)
        if reasons:
            RequestedQuestion.objects.create(request=request, question=question, reason_codes=reasons)
            added.append(question.key)
    record(
        AuditAction.CREATE,
        actor=actor,
        obj=request,
        new={"period": period.name, "deadline": deadline, "material_sub_topics": codes, "scopes": request.scopes, "questions": added},
    )
    return request


# Schedule per sub-consolidation (step 87) ---------------------------------------------------------

def _unit_chain(entity):
    """The units above an entity, nearest first."""
    out, unit = [], entity.unit
    while unit is not None:
        out.append(unit)
        unit = unit.parent
    return out


def schedule_for(request, entity) -> dict:
    """The open-on date and deadline that apply to an entity: per field the nearest sub-consolidation above it that
    sets it, else the deadline of the request (and no open-on date)."""
    rows = {s.unit_id: s for s in request.schedules.all()}
    opens_on, deadline = None, None
    for unit in _unit_chain(entity):
        row = rows.get(unit.id)
        if row is None:
            continue
        opens_on = opens_on or row.opens_on
        deadline = deadline or row.deadline
    return {"opens_on": opens_on, "deadline": deadline or request.deadline}


@transaction.atomic
def set_schedule(actor, request, unit, opens_on, deadline):
    """Only the group admin sets dates (SPEC 4). Empty dates remove the own schedule of the unit."""
    require(actor, Action.MANAGE_DATA_REQUEST, request.group)
    if unit.group_id != request.group_id:
        raise DataRequestError("datarequest.error.unit_other_group")
    if opens_on and deadline and opens_on > deadline:
        raise DataRequestError("datarequest.error.opens_after_deadline")
    row = request.schedules.filter(unit=unit).first()
    old = {"opens_on": row.opens_on, "deadline": row.deadline} if row else {"opens_on": None, "deadline": None}
    new = {"opens_on": opens_on, "deadline": deadline}
    if old == new:
        return row
    if not opens_on and not deadline:
        row.delete()
        row = None
    elif row is None:
        row = UnitSchedule.objects.create(request=request, unit=unit, opens_on=opens_on, deadline=deadline)
    else:
        row.opens_on, row.deadline = opens_on, deadline
        row.save(update_fields=["opens_on", "deadline"])
    record(AuditAction.UPDATE, actor=actor, obj=unit, old=old, new=new, reason="Data request schedule of the sub-consolidation.")
    return row


def needs_update(request) -> bool:
    """True when the DMA was approved again after the last update, or a newer question catalogue was released."""
    assessment = request.assessment
    assessment.refresh_from_db()
    if not assessment.is_approved:
        return False
    catalogue = current_catalogue()
    return assessment.approved_at != request.based_on_approval_at or (catalogue is not None and catalogue.id != request.catalogue_id)


def _required_keys(request):
    return sorted(rq.question.key for rq in request.requested_questions.filter(is_required=True).select_related("question"))


@transaction.atomic
def update_request(actor, request):
    """After the DMA was approved again, or a new catalogue was released: add new questions and mark questions
    that are no longer needed. Existing questions move to the newest catalogue by key (an old key such as E1 is read
    as its v3 key E1_1, see keys.py). Nothing is deleted."""
    require(actor, Action.MANAGE_DATA_REQUEST, request.group)
    assessment = _approved_assessment(request.period)
    catalogue = current_catalogue()
    codes = material_codes_of(assessment)
    old = {
        "catalogue": request.catalogue.version,
        "material_sub_topics": request.material_sub_topics,
        "scopes": request.scopes,
        "required": _required_keys(request),
    }
    now = timezone.now()
    existing = {current_key(rq.question.key): rq for rq in request.requested_questions.select_related("question")}
    for question in catalogue.questions.all():
        reasons = required_reasons(question, codes)
        rq = existing.pop(question.key, None)
        if rq is None:
            if reasons:
                RequestedQuestion.objects.create(request=request, question=question, reason_codes=reasons)
            continue
        rq.question = question
        rq.is_required = bool(reasons)
        rq.reason_codes = reasons or rq.reason_codes
        rq.no_longer_required_at = None if reasons else (rq.no_longer_required_at or now)
        rq.save(update_fields=["question", "is_required", "reason_codes", "no_longer_required_at"])
    for rq in existing.values():  # a question that is not in the new catalogue: keep it with its answers, marked
        if rq.is_required:
            rq.is_required = False
            rq.no_longer_required_at = now
            rq.save(update_fields=["is_required", "no_longer_required_at"])
    request.catalogue = catalogue
    request.material_sub_topics = codes
    request.scopes = scopes_of(assessment)
    request.based_on_approval_at = assessment.approved_at
    request.updated_at = now
    request.save(update_fields=["catalogue", "material_sub_topics", "scopes", "based_on_approval_at", "updated_at"])
    new = {"catalogue": catalogue.version, "material_sub_topics": codes, "scopes": request.scopes, "required": _required_keys(request)}
    record(AuditAction.UPDATE, actor=actor, obj=request, old=old, new=new)
    return request


# Sites --------------------------------------------------------------------------------------------

SITE_FIELDS = ["name", "site_type", "country", "is_active"]


def _site_snapshot(site):
    return {name: getattr(site, name) for name in SITE_FIELDS}


def _check_site_fields(name, site_type, country):
    if not (name or "").strip():
        raise DataRequestError("site.error.name_required")
    if site_type not in SiteType.values:
        raise DataRequestError("site.error.type")
    from core.choices import country_codes

    if country not in country_codes():  # ISO 3166-1 alpha-2 (step 63)
        raise DataRequestError("site.error.country")


@transaction.atomic
def add_site(actor, entity, name, site_type, country):
    require(actor, Action.EDIT_ENTITY_DATA, entity)
    country = (country or "").strip().upper()
    _check_site_fields(name, site_type, country)
    if Site.objects.filter(entity=entity, name=name.strip()).exists():
        raise DataRequestError("site.error.duplicate")
    site = Site.objects.create(entity=entity, name=name.strip(), site_type=site_type, country=country)
    record(AuditAction.CREATE, actor=actor, obj=site, new=_site_snapshot(site))
    return site


@transaction.atomic
def update_site(actor, site, **fields):
    require(actor, Action.EDIT_ENTITY_DATA, site.entity)
    old = _site_snapshot(site)
    for name, value in fields.items():
        if name not in SITE_FIELDS:
            raise ValueError(name)
        setattr(site, name, value.strip().upper() if name == "country" else value)
    _check_site_fields(site.name, site.site_type, site.country)
    site.save()
    record(AuditAction.UPDATE, actor=actor, obj=site, old=old, new=_site_snapshot(site))
    return site


# Answers ------------------------------------------------------------------------------------------

def _answer_snapshot(answer):
    return {
        "question": answer.requested_question.question.key,
        "site": answer.site.name if answer.site_id else None,
        "kind": answer.kind,
        "value": None if answer.value is None else answer.value.quantize(Decimal("0.000001")),
        "unit": answer.unit,
        "text": answer.text,
        "label": answer.label,
        "reason": answer.reason,
        **({"source": answer.source} if answer.source else {}),  # step 64; left out when empty, as before
    }


def _parse_value(value):
    if value is None or value == "":
        raise DataRequestError("answer.error.value_required")
    if isinstance(value, float):
        raise DataRequestError("answer.error.value_number")  # never accept floats: exact decimals only
    try:
        number = numbers.parse(value)  # in the notation of the user (SPEC 5.7)
    except (numbers.NumberFormatError, InvalidOperation, ValueError):
        raise DataRequestError("answer.error.value_number") from None
    if number is None:
        raise DataRequestError("answer.error.value_required")
    if not number.is_finite() or number < 0 or number > MAX_VALUE:
        raise DataRequestError("answer.error.value_number")
    if number.as_tuple().exponent < -6:
        raise DataRequestError("answer.error.value_decimals")
    return number


@transaction.atomic
def save_answer(actor, entity, requested_question, *, site=None, kind="", value=None, text="", label=AnswerLabel.MEASURED, reason="",
                source=None):
    request = requested_question.request
    period = request.period
    question = requested_question.question
    require(actor, Action.EDIT_ENTITY_DATA, entity, period, theme=theme_of(question))
    if entity.group_id != request.group_id:
        raise DataRequestError("answer.error.wrong_entity")
    if not requested_question.is_required:
        raise DataRequestError("answer.error.not_required")
    if not applies_to_entity(requested_question, codes_for_entity(request, entity)):
        raise DataRequestError("answer.error.not_for_entity")
    from .conditions import condition_met

    if not condition_met(question, request):
        raise DataRequestError("answer.error.not_for_entity")  # the group has not switched this question on (step 27)
    if question.answer_type == AnswerType.SITES:
        raise DataRequestError("answer.error.use_sites")
    if question.level == Level.SITE:
        if site is None or site.entity_id != entity.id or not site.is_active:
            raise DataRequestError("answer.error.site_required")
    elif site is not None:
        raise DataRequestError("answer.error.no_site")
    if label not in AnswerLabel.values:
        raise DataRequestError("answer.error.label")
    reason = (reason or "").strip()
    text = (text or "").strip()
    if label != AnswerLabel.MEASURED and not reason:
        raise DataRequestError("answer.error.reason_required")

    # The audit lock first (the change is logged below anyway): two users who fill the same empty cell at the same
    # time then save one after the other, and the second one replaces the first, instead of an error (load test, SPEC 8).
    lock_chain()
    # NO KEY: a running calculation checks its foreign keys to answers (FOR KEY SHARE); a plain FOR UPDATE would block it.
    existing = Answer.objects.select_for_update(no_key=True).filter(requested_question=requested_question, entity=entity, site=site)
    if label == AnswerLabel.NOT_APPLICABLE:
        if existing.exclude(label=AnswerLabel.NOT_APPLICABLE).exists():
            raise DataRequestError("answer.error.remove_values_first")
        kind, number, unit, text = "", None, "", ""
    else:
        if existing.filter(label=AnswerLabel.NOT_APPLICABLE).exists():
            raise DataRequestError("answer.error.remove_not_applicable_first")
        keys = kind_keys_of(question, request)
        if keys or is_from_group_list(question):
            if kind not in keys:
                raise DataRequestError("answer.error.kind_required")
        else:
            kind = ""
        if question.answer_type == AnswerType.NUMBER:
            number = _parse_value(value)
            unit = question.unit_for(kind)
            if unit in WHOLE_NUMBER_UNITS and number != number.to_integral_value():
                raise DataRequestError("answer.error.whole_number")  # a count of people (S1, step 27)
            if question.needs_text(kind) and not (text or "").strip():
                raise DataRequestError("answer.error.text_required")
        else:  # text answer: a NACE code, or a country code (step 57)
            number, unit = None, ""
            text = text.upper()
            if question.key in COUNTRY_QUESTIONS:
                if not is_country_code(text):
                    raise DataRequestError("answer.error.country")
            elif not NACE_PATTERN.fullmatch(text):
                raise DataRequestError("answer.error.nace")

    answer = existing.filter(kind=kind).first()
    old = _answer_snapshot(answer) if answer else None
    if answer is None:
        answer = Answer(requested_question=requested_question, entity=entity, site=site, kind=kind)
    answer.value, answer.unit, answer.text, answer.label, answer.reason = number, unit, text, label, reason
    if source is not None:  # None keeps the saved source (the screen per question has no source field)
        answer.source = (source or "").strip()
        if len(answer.source) > 300:
            raise DataRequestError("answer.error.source_too_long")
    answer.entered_by = actor
    answer.save()
    record(AuditAction.UPDATE if old else AuditAction.CREATE, actor=actor, obj=answer, old=old, new=_answer_snapshot(answer),
           reason=entered_for_entity_note(actor, entity))
    return answer


@transaction.atomic
def delete_answer(actor, answer):
    require(actor, Action.EDIT_ENTITY_DATA, answer.entity, answer.requested_question.request.period,
            theme=theme_of(answer.requested_question.question))
    from attachments.services import attachments_for

    if attachments_for(answer).exists():
        raise DataRequestError("answer.error.remove_evidence_first")
    record(AuditAction.DELETE, actor=actor, obj=answer, old=_answer_snapshot(answer), reason=entered_for_entity_note(actor, answer.entity))
    answer.delete()


# Progress -----------------------------------------------------------------------------------------

@dataclass
class Slot:
    site: Site | None
    answers: list = field(default_factory=list)
    evidence_missing: int = 0
    kinds: tuple = ()  # the kinds of the question; each one needs its own answer
    group_key: tuple = ()  # step 71: (input grid group, site id), the unit that one evidence covers

    @property
    def answered(self):
        """Delivered: not applicable with a reason, or a value for every kind (0 counts, empty does not). An empty field
        is never read as 0 (owner decision, 10 December 2026)."""
        if any(a.label == AnswerLabel.NOT_APPLICABLE for a in self.answers):
            return True
        if not self.kinds:
            return bool(self.answers)
        return set(self.kinds) <= {a.kind for a in self.answers}

    @property
    def missing_kinds(self):
        if any(a.label == AnswerLabel.NOT_APPLICABLE for a in self.answers):
            return []
        return [k for k in self.kinds if k not in {a.kind for a in self.answers}]


@dataclass
class QuestionStatus:
    requested_question: RequestedQuestion
    slots: list = field(default_factory=list)
    blocked: bool = False  # site-level question but the entity has no sites yet
    waiting_for_group: bool = False  # the kinds come from a list of the group that is still empty (key materials)
    sites_count: int = 0

    @property
    def question(self):
        return self.requested_question.question

    @property
    def complete(self):
        if self.question.answer_type == AnswerType.SITES:
            return self.sites_count > 0
        return not self.blocked and not self.waiting_for_group and all(s.answered and s.evidence_missing == 0 for s in self.slots)

    @property
    def evidence_missing(self):
        return sum(s.evidence_missing for s in self.slots)


def entity_status(request, entity) -> list[QuestionStatus]:
    from .conditions import condition_met

    from attachments.models import Attachment
    from django.contrib.contenttypes.models import ContentType

    sites = list(entity.sites.filter(is_active=True))
    answers = list(
        Answer.objects.filter(requested_question__request=request, entity=entity).select_related("site", "requested_question")
    )
    answer_type = ContentType.objects.get_for_model(Answer)
    with_evidence = set(
        Attachment.objects.filter(linked_type=answer_type, linked_id__in=[str(a.id) for a in answers]).values_list("linked_id", flat=True)
    )
    statuses = []
    codes = codes_for_entity(request, entity)
    for rq in request.requested_questions.filter(is_required=True).select_related("question"):
        if not applies_to_entity(rq, codes) or not condition_met(rq.question, request):
            continue
        q = rq.question
        status = QuestionStatus(requested_question=rq, sites_count=len(sites))
        if q.answer_type != AnswerType.SITES:
            targets = sites if q.level == Level.SITE else [None]
            status.blocked = q.level == Level.SITE and not sites
            keys = tuple(kind_keys_of(q, request))
            status.waiting_for_group = is_from_group_list(q) and not keys
            for site in targets:
                slot = Slot(site=site, kinds=keys)
                slot.answers = [a for a in answers if a.requested_question_id == rq.id and a.site_id == (site.id if site else None)]
                if q.evidence_required:
                    slot.evidence_missing = sum(1 for a in slot.answers if a.label != AnswerLabel.NOT_APPLICABLE)
                status.slots.append(slot)
        statuses.append(status)
    _evidence_per_group(statuses, with_evidence)
    return statuses


def _evidence_per_group(statuses, with_evidence):
    """Step 71: evidence is asked once per group of the input grid at one location (the accordion group, for example
    'Natural gas and stationary fuels' at Plant A1). A file or a source reference on any answer of that group covers
    every answer of the group. The grid (grid._evidence_per_block) uses the same groups."""
    from . import groups
    from .grid import topic_of

    covered = set()
    for status in statuses:
        q = status.question
        topic = topic_of(q)
        name = groups.group_of(topic, q)
        for slot in status.slots:
            key = (topic, name, slot.site.id if slot.site else 0)
            slot.group_key = key
            if any(str(a.id) in with_evidence or (a.source or "").strip() for a in slot.answers):
                covered.add(key)
    for status in statuses:
        for slot in status.slots:
            if slot.evidence_missing and slot.group_key in covered:
                slot.evidence_missing = 0


def is_complete(request, entity, statuses=None) -> bool:
    """statuses: the result of entity_status for this request and entity, when the caller has it already."""
    return all(s.complete for s in (entity_status(request, entity) if statuses is None else statuses))


def request_for(period):
    return DataRequest.objects.filter(period=period).first() if period else None


def current_request(group):
    return request_for(current_period(group))


# Responsible name per question (step 35) ------------------------------------------------------------

def responsibles(request, entity) -> dict:
    """requested question id -> name, for one entity."""
    from .models import QuestionResponsible

    return dict(QuestionResponsible.objects.filter(entity=entity, requested_question__request=request)
                .values_list("requested_question_id", "name"))


@transaction.atomic
def set_responsibles(actor, entity, request, names: dict) -> int:
    """Store the names {requested question id: name}. An empty name removes it. Rights and lock per theme, as for an
    answer. Returns the number of changes; every change is in the audit trail."""
    from .models import QuestionResponsible

    changed = 0
    current = {r.requested_question_id: r for r in QuestionResponsible.objects.filter(entity=entity, requested_question__request=request)}
    for rq in request.requested_questions.filter(id__in=list(names)).select_related("question"):
        name = (names[rq.id] or "").strip()[:100]
        found = current.get(rq.id)
        if (found.name if found else "") == name:
            continue
        require(actor, Action.EDIT_ENTITY_DATA, entity, request.period, theme=theme_of(rq.question))
        if found and not name:
            record(AuditAction.DELETE, actor=actor, obj=found, old={"question": rq.question.key, "name": found.name})
            found.delete()
        elif found:
            old = {"question": rq.question.key, "name": found.name}
            found.name, found.updated_by = name, actor
            found.save()
            record(AuditAction.UPDATE, actor=actor, obj=found, old=old, new={"question": rq.question.key, "name": name})
        else:
            new = QuestionResponsible.objects.create(entity=entity, requested_question=rq, name=name, updated_by=actor)
            record(AuditAction.CREATE, actor=actor, obj=new, new={"question": rq.question.key, "name": name})
        changed += 1
    return changed
