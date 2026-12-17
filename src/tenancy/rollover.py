"""Start a new reporting period from the previous one (SPEC 5.11, step 41).

The group's settings and texts come over as a draft: the DMA, the topic sections with their texts, yes/no answers,
policies, actions, targets and lists, the phase-in column with the omitted datapoints, and the scope 3 category
statuses. Numbers of the year do not: entity answers, scope 3 amounts, amounts and counts in group answers and the
group's own biodiversity metrics stay empty, because empty is "not reported" (SPEC 5.3). Evidence, comments,
submissions, reviews, calculation runs and approvals are not copied either.

Every copied record is written to the audit trail with the source period as the reason."""

from dataclasses import dataclass, field

from django.db import transaction
from django.forms.models import model_to_dict
from django.utils import timezone

from access.policy import Action, require
from audit.models import AuditAction
from audit.services import record

from .models import PeriodStatus, ReportingPeriod

# What happens with each table that holds data of a period. A test checks that every model with a period (directly or
# through its parent) is in one of these two lists, so a new table is never forgotten without a decision.
COPIED = [
    "materiality.MaterialityAssessment", "materiality.SubTopicAssessment", "materiality.EntitySpecificTopic",
    "materiality.IRO", "disclosures.DisclosureSection", "disclosures.NarrativeAnswer", "disclosures.RiskClassification",
    "disclosures.Policy", "disclosures.Action", "disclosures.Target", "disclosures.TargetValue",
    "disclosures.WaterStressSite", "disclosures.KeyMaterial", "disclosures.Pollutant", "disclosures.KeyProduct",
    "disclosures.SupplierCategory", "disclosures.CountryRegion", "disclosures.BiodiversityLocation",
    "esrs.PhaseInColumn", "esrs.PhaseInChoice", "esrs.DatapointAnswer", "scope3.Scope3Category",
]
NOT_COPIED = [
    "disclosures.BiodiversityMetric",  # a value of the year
    "datarequests.DataRequest", "datarequests.RequestedQuestion", "datarequests.Answer",  # started again; numbers
    "datarequests.UnitSchedule",  # dates of the old request; the new request is started again (step 87)
    "datarequests.QuestionResponsible",  # belongs to a requested question of the old request
    "scope3.SpendLine", "scope3.Scope3Submission", "submissions.EntitySubmission",
    "attachments.Attachment", "review.ReviewComment", "review.CommentReply", "review.CommentStatusChange",
    "review.EntityReview", "review.PeriodApproval", "calculations.CalculationRun", "calculations.EmissionResult",
    "calculations.EnergyResult", "calculations.BiogenicResult",
]


class RolloverError(ValueError):
    pass


@dataclass
class Result:
    source: ReportingPeriod
    copied: dict = field(default_factory=dict)  # model label -> number of records
    skipped: list = field(default_factory=list)  # codes or datapoint ids not in the standard of the new period

    @property
    def total(self):
        return sum(self.copied.values())


def can_start(period) -> bool:
    """True when the period is empty enough to be filled from the previous one, and there is one."""
    return _problem(period) is None


def _problem(period):
    from disclosures.models import DisclosureSection
    from esrs.models import DatapointAnswer, PhaseInChoice, PhaseInColumn
    from materiality.models import MaterialityAssessment
    from scope3.models import Scope3Category

    if period.started_from_id is not None:
        return "rollover.error.already_started"
    if period.status == PeriodStatus.CLOSED:
        return "rollover.error.closed"
    if period.previous() is None:
        return "rollover.error.no_previous"
    for model in (MaterialityAssessment, DisclosureSection, DatapointAnswer, PhaseInColumn, PhaseInChoice, Scope3Category):
        if model.objects.filter(period=period).exists():
            return "rollover.error.not_empty"
    return None


class _Copier:
    def __init__(self, actor, source, target):
        self.actor, self.source, self.target = actor, source, target
        self.result = Result(source=source)
        self.reason = f"Copied from {source.name}"
        self.now = timezone.now()

    def save(self, obj, **overrides):
        """Store a copy of obj with the overrides and log it."""
        obj.pk = None
        obj.id = None
        for name, value in overrides.items():
            setattr(obj, name, value)
        for name in ("updated_by", "changed_by", "created_by"):
            if hasattr(obj, f"{name}_id") and name not in overrides:
                setattr(obj, name, self.actor)
        obj.save()
        label = obj._meta.label
        self.result.copied[label] = self.result.copied.get(label, 0) + 1
        new = {k: v for k, v in model_to_dict(obj).items() if not isinstance(v, list) and k != "id"}
        record(AuditAction.CREATE, actor=self.actor, obj=obj, new={**new, "copied_from": self.source.name}, reason=self.reason)
        return obj

    # DMA (SPEC 5.2) ----------------------------------------------------------------------------------------------

    def dma(self):
        from materiality.catalogue import catalogue_for
        from materiality.models import MaterialityAssessment, SubTopic, SubTopicAssessment

        olds = list(MaterialityAssessment.objects.filter(period=self.source).order_by("id"))  # all of them: the group row and every unit row
        self.iros, self.sub_topics = {}, {}
        if not olds:
            return
        catalogue = catalogue_for(self.target)
        if catalogue is None:
            self.result.skipped.append("DMA")
            return
        new_subs = {(s.topic.code, s.code): s for s in SubTopic.objects.filter(topic__catalogue=catalogue).select_related("topic")}
        for old in olds:
            self._dma_one(old, catalogue, new_subs)

    def _dma_one(self, old, catalogue, new_subs):
        from materiality.models import MaterialityAssessment, SubTopicAssessment

        assessment = self.save(MaterialityAssessment.objects.get(pk=old.pk), period=self.target, catalogue=catalogue,
                               status="draft", approved_by=None, approved_at=None, approval_record=None, reopened_by=None,
                               reopened_at=None, reopen_reason="")
        from materiality.services import is_derived

        if is_derived(old):  # the top of a group with DMAs of its parts is derived again (step 86): only its thresholds
            return
        for item in old.items.select_related("sub_topic__topic", "entity_specific_topic").order_by("id"):
            if item.sub_topic_id:
                sub = new_subs.get((item.sub_topic.topic.code, item.sub_topic.code))
                if sub is None:
                    self.result.skipped.append(item.sub_topic.code)
                    continue
                self.sub_topics[item.sub_topic_id] = sub
                est = None
            else:
                sub = None
                est = self.save(item.entity_specific_topic, assessment=assessment)
            self._item(item, assessment, sub, est)
        if old.items.exists() or old.unit_id is not None or old.entity_id is not None:  # an empty group row (thresholds only) stays empty
            for s in new_subs.values():  # sub-topics that are new in the standard of the new period start empty
                SubTopicAssessment.objects.get_or_create(assessment=assessment, sub_topic=s)

    def _item(self, item, assessment, sub, est):
        from materiality.models import SubTopicAssessment

        units, entities, iros = list(item.applies_to_units.all()), list(item.applies_to_entities.all()), list(item.iros.all())
        copy = self.save(SubTopicAssessment.objects.get(pk=item.pk), assessment=assessment, sub_topic=sub, entity_specific_topic=est)
        copy.applies_to_units.set(units)
        copy.applies_to_entities.set(entities)
        for iro in iros:
            old_id = iro.id
            self.iros[old_id] = self.save(iro, item=copy)

    # Topic sections (SPEC 5.5, 5.6, 5.8 to 5.10) ------------------------------------------------------------------

    def sections(self):
        from disclosures import reference
        from disclosures.models import DisclosureSection

        old_sections = list(DisclosureSection.objects.filter(period=self.source).order_by("topic_code"))
        if not old_sections:
            return
        try:
            ref = reference.for_period(self.target)
        except reference.NoReference:
            self.result.skipped.extend(s.topic_code for s in old_sections)
            return
        for old in old_sections:
            new = self.save(DisclosureSection.objects.get(pk=old.pk), period=self.target, reference_sha256=ref.sha256,
                            status="draft", approved_by=None, approved_at=None, approval_record=None, reopened_by=None,
                            reopened_at=None, reopen_reason="")
            self._section_content(old, new)

    def _known(self, datapoint_id):
        from esrs import catalogue

        if not hasattr(self, "_ids"):
            self._ids = {d["id"] for d in catalogue.load().datapoints}
        if datapoint_id in self._ids:
            return True
        self.result.skipped.append(datapoint_id)
        return False

    def _section_content(self, old, new):
        for a in old.answers.order_by("id"):
            if not (a.not_applicable or a.text.strip() or a.year is not None):
                continue  # an amount or a count of the year
            if self._known(a.datapoint_id):
                self.save(a, section=new, amount=None)
        for r in old.risk_classifications.order_by("id"):
            if r.iro_id in self.iros:
                self.save(r, section=new, iro=self.iros[r.iro_id])
        policies = {}
        for p in old.policies.order_by("id"):
            iros, subs = list(p.iros.values_list("id", flat=True)), list(p.sub_topics.values_list("id", flat=True))
            old_id = p.id
            copy = self.save(p, section=new)
            copy.iros.set(self._mapped(iros, self.iros))
            copy.sub_topics.set(self._mapped(subs, self.sub_topics))
            policies[old_id] = copy
        actions = {}
        for a in old.actions.order_by("id"):
            pol, iros, old_id = list(a.policies.values_list("id", flat=True)), list(a.iros.values_list("id", flat=True)), a.id
            copy = self.save(a, section=new)
            copy.policies.set(self._mapped(pol, policies))
            copy.iros.set(self._mapped(iros, self.iros))
            actions[old_id] = copy
        for t in old.targets.order_by("id"):
            pol, act = list(t.policies.values_list("id", flat=True)), list(t.actions.values_list("id", flat=True))
            iros, values, old_id = list(t.iros.values_list("id", flat=True)), list(t.values.order_by("id")), t.id
            copy = self.save(t, section=new)
            copy.policies.set(self._mapped(pol, policies))
            copy.actions.set(self._mapped(act, actions))
            copy.iros.set(self._mapped(iros, self.iros))
            for v in values:
                self.save(v, target=copy)
        for name in ("water_stress_sites", "key_materials", "pollutants", "key_products", "supplier_categories", "country_regions"):
            for obj in getattr(old, name).order_by("id"):
                self.save(obj, section=new)
        for loc in old.biodiversity_locations.order_by("id"):
            if loc.iro_id in self.iros:
                self.save(loc, section=new, iro=self.iros[loc.iro_id])

    @staticmethod
    def _mapped(ids, mapping):
        return [mapping[i] for i in ids if i in mapping]

    # Phase-in, group answers and scope 3 statuses --------------------------------------------------------------

    def rest(self):
        from esrs.models import DatapointAnswer, PhaseInChoice, PhaseInColumn
        from scope3.models import Scope3Category

        column = PhaseInColumn.objects.filter(period=self.source).first()
        if column is not None:
            self.save(column, period=self.target)
        for c in PhaseInChoice.objects.filter(period=self.source).order_by("id"):
            if self._known(c.datapoint_id):
                self.save(c, period=self.target)
        for a in DatapointAnswer.objects.filter(period=self.source).order_by("id"):
            if not (a.not_applicable or a.text.strip()):
                continue  # a value of the year
            if self._known(a.datapoint_id):
                self.save(a, period=self.target, value=None)
        for c in Scope3Category.objects.filter(period=self.source).order_by("number"):
            self.save(c, period=self.target, updated_at=self.now)


@transaction.atomic
def start_from_previous(actor, period) -> Result:
    """Fill an empty new period from the previous period of the group, once. Only the group admin."""
    require(actor, Action.MANAGE_PERIODS, period.group)
    period = ReportingPeriod.objects.select_for_update().get(pk=period.pk)
    problem = _problem(period)
    if problem:
        raise RolloverError(problem)
    source = period.previous()
    copier = _Copier(actor, source, period)
    copier.dma()
    copier.sections()
    copier.rest()
    period.started_from = source
    period.save(update_fields=["started_from"])
    result = copier.result
    record(AuditAction.UPDATE, actor=actor, obj=period, old={"started_from": None},
           new={"started_from": source.name, "copied": result.copied, "skipped": result.skipped}, reason=copier.reason)
    return result
