"""Kinds of a question, also as a combination of axes (step 22).

A question either lists its kinds ({key, unit}) or gives axes; the kinds are then every combination, one cell each,
for example hazardousness x waste treatment (2 x 7) or gender x contract (4 x 2). A combined kind key joins the parts
with SEP ("hazardous.recycling"). Every kind must be filled in; 0 is allowed, empty is not delivered (SPEC 5.3).

A question may name 'text_parts': a combined kind with one of these parts needs a short text with its value, for
example "other recovery" in E5-5 (step 24). The kind then carries text_required."""

from itertools import product

SEP = "."


def expand(question: dict) -> list:
    """The kinds of a catalogue question: its 'kinds', or every combination of its 'axes' in the question's unit."""
    if question.get("axes"):
        unit = question.get("unit", "")
        text_parts = set(question.get("text_parts", []))
        out = []
        for combo in product(*question["axes"]):
            kind = {"key": SEP.join(combo), "unit": unit, "parts": list(combo)}
            if text_parts & set(combo):
                kind["text_required"] = True
            out.append(kind)
        return out
    return question.get("kinds", [])


def parts(kind: str) -> list:
    return kind.split(SEP) if kind else []


def label(kind: str) -> str:
    """'Hazardous · Recycling' from 'hazardous.recycling': the text of each part from the language file."""
    from core.texts import t

    return " · ".join(t(f"kind.{p}") for p in parts(kind))
