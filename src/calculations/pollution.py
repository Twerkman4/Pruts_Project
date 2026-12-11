"""Pollution metrics of ESRS E2-4 paragraphs 15 and 16 (step 30a). Deterministic code, exact decimals, nothing stored.

Per site the entity gives the amount of each material pollutant that the group admin listed (E2_1, kg, including
accidents); per entity the primary microplastics manufactured or used and directly released (E2_2, kg). The tool adds
them up per pollutant and medium for an entity, a sub-consolidation or the group. Empty is not delivered (SPEC 5.3)."""

from dataclasses import dataclass
from decimal import Decimal

from datarequests.kinds import POLLUTANTS, pollutant_id

MICROPLASTICS = "E2_2"
MICRO_KINDS = ["microplastics_used", "microplastics_released"]


def _sum(values):
    values = [v for v in values if v is not None]
    return sum(values, Decimal("0")) if values else None


def values(request, entities) -> list:
    """(entity id, site id, pollutant id or microplastics kind, kg) for every delivered answer of E2_1 and E2_2."""
    from datarequests.models import Answer, AnswerLabel

    out = []
    for a in (Answer.objects.filter(requested_question__request=request, entity__in=entities,
                                    requested_question__question__key__in=[POLLUTANTS, MICROPLASTICS])
              .exclude(label=AnswerLabel.NOT_APPLICABLE).exclude(value__isnull=True)
              .select_related("requested_question__question").order_by("id")):
        key = pollutant_id(a.kind) if a.requested_question.question.key == POLLUTANTS else a.kind
        out.append((a.entity_id, a.site_id, key, a.value))
    return out


@dataclass
class PollutantRow:
    pollutant: object
    kg: Decimal | None


@dataclass
class PollutionTotals:
    rows: list  # PollutantRow per listed pollutant, in the order of the list (medium, name)
    microplastics: dict  # kind -> kg or None


def totals(pollutant_list, rows) -> PollutionTotals:
    return PollutionTotals(
        rows=[PollutantRow(p, _sum(v for _, _, k, v in rows if k == p.id)) for p in pollutant_list],
        microplastics={m: _sum(v for _, _, k, v in rows if k == m) for m in MICRO_KINDS},
    )
