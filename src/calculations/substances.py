"""Substances of concern and substances of very high concern of ESRS E2-5 paragraphs 18 and 19 (step 30b).
Deterministic code, exact decimals, nothing stored.

Per entity: the weight of substances of concern (SoC) procured, manufactured, placed on the market and directly
released (E2_3, kg); the same for SVHC per main hazard class (E2_4, kg); SVHC used in production or services and
directly released per main hazard class (E2_5, kg). The tool adds them up per kind for an entity, a sub-consolidation
or the group, and gives the SVHC total per action over all hazard classes. Each substance counts once, under its main
hazard class, so the total has no double counting. Empty is not delivered (SPEC 5.3)."""

from dataclasses import dataclass
from decimal import Decimal

from datarequests.conditions import condition_met
from disclosures.pollutants import hazard_classes

SOC, SVHC, SVHC_USED = "E2_3", "E2_4", "E2_5"
SOC_ACTIONS = ["procured", "manufactured", "placed_on_market", "released"]
SVHC_ACTIONS = SOC_ACTIONS
USED_ACTIONS = ["used", "released"]


def _sum(values):
    values = [v for v in values if v is not None]
    return sum(values, Decimal("0")) if values else None


def values(request, entities) -> list:
    """(question key, kind, kg) for every delivered answer of E2_3 to E2_5 that the group has switched on."""
    from datarequests.models import Answer, AnswerLabel

    out, asked = [], {}
    for a in (Answer.objects.filter(requested_question__request=request, entity__in=entities,
                                    requested_question__question__key__in=[SOC, SVHC, SVHC_USED])
              .exclude(label=AnswerLabel.NOT_APPLICABLE).exclude(value__isnull=True)
              .select_related("requested_question__question").order_by("id")):
        question = a.requested_question.question
        if question.key not in asked:
            asked[question.key] = condition_met(question, request)
        if asked[question.key]:
            out.append((question.key, a.kind, a.value))
    return out


@dataclass
class SubstanceTotals:
    soc: dict  # action -> kg or None
    svhc: list  # (hazard class id, {action: kg or None}) per hazard class, in the order of the file
    svhc_total: dict  # action -> kg or None, over all hazard classes
    used: list  # (hazard class id, {action: kg or None})
    used_total: dict


def totals(rows) -> SubstanceTotals:
    def amount(key, kind):
        return _sum(v for k, kd, v in rows if k == key and kd == kind)

    classes = hazard_classes().ids
    svhc = [(h, {a: amount(SVHC, f"{h}.{a}") for a in SVHC_ACTIONS}) for h in classes]
    used = [(h, {a: amount(SVHC_USED, f"{h}.{a}") for a in USED_ACTIONS}) for h in classes]
    return SubstanceTotals(
        soc={a: amount(SOC, f"soc_{a}") for a in SOC_ACTIONS},
        svhc=svhc,
        svhc_total={a: _sum(row[a] for _, row in svhc) for a in SVHC_ACTIONS},
        used=used,
        used_total={a: _sum(row[a] for _, row in used) for a in USED_ACTIONS},
    )
