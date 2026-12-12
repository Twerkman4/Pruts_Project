"""Data quality overview (SPEC 5.4, step 37): counts of answers per label and the spend-based share of scope 3.
Deterministic code, exact decimals; a share is rounded half up to 0.1 % for display only."""

from decimal import ROUND_HALF_UP, Decimal

from datarequests.grid import topic_of
from datarequests.models import Answer, AnswerLabel

ONE_DECIMAL = Decimal("0.1")
LABELS = [AnswerLabel.MEASURED, AnswerLabel.ESTIMATED, AnswerLabel.NOT_APPLICABLE]


def share(part, total):
    if not total:
        return None
    return (Decimal(part) / Decimal(total) * 100).quantize(ONE_DECIMAL, rounding=ROUND_HALF_UP)


def _counts(answers):
    total = len(answers)
    out = {"total": total}
    for label in LABELS:
        n = sum(1 for a in answers if a.label == label)
        out[label] = {"count": n, "share": share(n, total)}
    return out


def answers_by_entity(request, entities) -> list:
    """Per entity: the counts of all its answers and per theme. One query for all answers."""
    answers = list(Answer.objects.filter(requested_question__request=request, entity__in=entities)
                   .select_related("requested_question__question"))
    rows = []
    for entity in entities:
        mine = [a for a in answers if a.entity_id == entity.id]
        themes = {}
        for a in mine:
            themes.setdefault(topic_of(a.requested_question.question), []).append(a)
        rows.append({
            "entity": entity, "all": _counts(mine),
            "themes": [(t, _counts(themes[t])) for t in sorted(themes, key=lambda t: (t != "ESRS2", t))],
        })
    return rows


def spend_based_share(run, entity) -> dict | None:
    """Of the scope 3 tonnes of the entity in the run: the part from spend lines (spend-based)."""
    if run is None:
        return None
    results = [r for r in run.emissions.filter(entity=entity, scope=3) if r.kg_co2e is not None]
    total = sum((r.kg_co2e for r in results), Decimal(0))
    spend = sum((r.kg_co2e for r in results if r.spend_line_id), Decimal(0))
    return {"total_kg": total, "spend_kg": spend, "share": share(spend, total)}
