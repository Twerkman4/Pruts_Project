"""Kinds of a question, also as a combination of axes (step 22).

A question either lists its kinds ({key, unit}) or gives axes; the kinds are then every combination, one cell each,
for example hazardousness x waste treatment (2 x 7) or gender x contract (4 x 2). A combined kind key joins the parts
with SEP ("hazardous.recycling"). Every kind must be filled in; 0 is allowed, empty is not delivered (SPEC 5.3)."""

from itertools import product

SEP = "."


def expand(question: dict) -> list:
    """The kinds of a catalogue question: its 'kinds', or every combination of its 'axes' in the question's unit."""
    if question.get("axes"):
        unit = question.get("unit", "")
        return [{"key": SEP.join(parts), "unit": unit, "parts": list(parts)} for parts in product(*question["axes"])]
    return question.get("kinds", [])


def parts(kind: str) -> list:
    return kind.split(SEP) if kind else []


def label(kind: str) -> str:
    """'Hazardous · Recycling' from 'hazardous.recycling': the text of each part from the language file."""
    from core.texts import t

    return " · ".join(t(f"kind.{p}") for p in parts(kind))
