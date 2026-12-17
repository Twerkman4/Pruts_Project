"""ESRS 2 basis (step 43, SPEC 5.12): the datapoints that the tool derives from what it already holds. Nobody types
them. Deterministic code; the texts come from the language file and the official catalogue."""

from dataclasses import dataclass

from core.texts import t
from esrs import catalogue
from materiality.models import IRO, AssessmentStatus, MaterialityAssessment

from . import structure


@dataclass(frozen=True)
class Derived:
    datapoint_id: str
    value: str  # plain English text, one line per item

    @property
    def name(self):
        return catalogue.load().datapoint(self.datapoint_id)["name"]


def _approved_assessment(period):
    assessment = MaterialityAssessment.objects.filter(period=period, unit__isnull=True, entity__isnull=True).first()
    return assessment if assessment is not None and assessment.status == AssessmentStatus.APPROVED else None


def material_topics(period):
    """The ESRS topics (E1 to G1) that are material in the approved DMA of the period, in ESRS order."""
    from .services import topic_status

    return [tp for tp in structure.TOPICS if topic_status(period, tp).material]


def _iro_line(iro):
    item = iro.item
    where = item.sub_topic.code if item.sub_topic_id else item.entity_specific_topic.name
    kind = t(f"dma.iro_type.{iro.iro_type}")
    if iro.iro_type == "impact":
        kind = f"{kind} ({t(f'dma.actuality_short.{iro.actuality}')}, {t(f'dma.effect_short.{iro.effect}')})"
    return f"{where} · {kind} · {iro.description}"


def _material_iros(period, assessment):
    from materiality.services import item_is_material

    items = [i for i in assessment.items.select_related("sub_topic__topic", "entity_specific_topic")
             if item_is_material(i, assessment)]
    return list(IRO.objects.filter(item__in=items).select_related("item__sub_topic__topic", "item__entity_specific_topic")
                .order_by("item__sub_topic__order", "item_id", "id"))


def reported_requirements(period):
    """The disclosure requirements that the tool reports: the ESRS 2 basis, and of each material topic every DR with
    at least one datapoint that the tool holds and that is not left out by a phase-in (IRO-2_05)."""
    from esrs.services import omitted_ids

    omitted = omitted_ids(period)
    out = list(structure.ESRS2_DRS)
    topics = set(material_topics(period))
    for d in catalogue.load().datapoints:
        if d["topic"] in topics and d["dr"] not in out and d["id"] not in omitted and catalogue.where_in_tool(d["id"]):
            out.append(d["dr"])
    return out


def _omitted_topics(period, omitted):
    """BP-2_02 (step 60): the topics with datapoints left out by a phase-in, with the number of datapoints."""
    counts = {}
    for datapoint_id in omitted:
        try:
            topic = catalogue.load().datapoint(datapoint_id)["topic"]
        except KeyError:
            continue
        counts[topic] = counts.get(topic, 0) + 1
    order = list(structure.SECTION_TOPICS)
    return "\n".join(t("esrs2.derived.omitted_topic", topic=topic, count=counts[topic])
                     for topic in sorted(counts, key=lambda c: order.index(c) if c in order else len(order)))


def derived(period):
    """The derived datapoints of the period, in catalogue order. Empty values say why (no approved DMA)."""
    from esrs.services import omitted_ids

    assessment = _approved_assessment(period)
    iros = _material_iros(period, assessment) if assessment else []
    omitted = sorted(omitted_ids(period))
    dp = catalogue.load().datapoint
    topics = sorted({i.item.sub_topic.topic.code if i.item.sub_topic_id else i.item.entity_specific_topic.name for i in iros},
                    key=lambda c: (c not in structure.TOPICS, structure.TOPICS.index(c) if c in structure.TOPICS else 0, c))
    values = {
        "ESRS26_BP-1_01": t("esrs2.derived.consolidated"),
        "ESRS26_BP-1_04": t("esrs2.derived.version", version=period.esrs_version),
        "ESRS26_BP-1_05": "\n".join(f"{i} {dp(i)['name']}" for i in omitted) or t("esrs2.derived.no_phase_in"),
        "ESRS26_BP-2_02": _omitted_topics(period, omitted) or t("esrs2.derived.no_phase_in"),
        "ESRS26_BP-2_09": t("esrs2.derived.phase_in_used", count=len(omitted)) if omitted else t("esrs2.derived.phase_in_not_used"),
        "ESRS26_IRO-1_06": assessment.approved_at.date().isoformat() if assessment and assessment.approved_at else t("esrs2.derived.dma_open"),
        "ESRS26_IRO-2_01": "\n".join(_iro_line(i) for i in iros) or t("esrs2.derived.no_iros"),
        "ESRS26_IRO-2_02": ", ".join(topics) or t("esrs2.derived.no_iros"),
        "ESRS26_IRO-2_05": ", ".join(reported_requirements(period)),
    }
    return [Derived(i, values[i]) for i in structure.ESRS2_DERIVED]
