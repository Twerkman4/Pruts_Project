"""Kinds of a question, also as a combination of axes (step 22).

A question either lists its kinds ({key, unit}) or gives axes; the kinds are then every combination, one cell each,
for example hazardousness x waste treatment (2 x 7) or gender x contract (4 x 2). A combined kind key joins the parts
with SEP ("hazardous.recycling"). Every kind must be filled in; 0 is allowed, empty is not delivered (SPEC 5.3).

A question may name 'text_parts': a combined kind with one of these parts needs a short text with its value, for
example "other recovery" in E5-5 (step 24). The kind then carries text_required."""

import re
from itertools import product

SEP = "."

# Questions whose kinds come from a list of the group, not from the catalogue (step 24b): the weight per key material
# (E5_3) has a total and a secondary part for every key material that the group admin lists in the E5 section.
KEY_MATERIALS = "E5_3"
MATERIAL_PARTS = ["total", "secondary"]
_MATERIAL = re.compile(r"km(\d+)")
# The amount per material pollutant (E2_1, step 30a): one kind 'pl<id>' for every pollutant that the group admin
# lists in the E2 section, for air, water or soil.
POLLUTANTS = "E2_1"
_POLLUTANT = re.compile(r"pl(\d+)")


def is_from_group_list(question) -> bool:
    return question.key in (KEY_MATERIALS, POLLUTANTS)


def pollutant_part(pollutant_id) -> str:
    return f"pl{pollutant_id}"


def pollutant_id(part):
    """The pollutant id of a kind 'pl12', else None."""
    found = _POLLUTANT.fullmatch(part or "")
    return int(found.group(1)) if found else None


def material_part(material_id) -> str:
    return f"km{material_id}"


def material_id(part):
    """The key material id of a kind part 'km12', else None."""
    found = _MATERIAL.fullmatch(part or "")
    return int(found.group(1)) if found else None


def keys_of(question, request) -> list:
    """The kind keys of a question in a data request: from the catalogue, or from the group's list."""
    if not is_from_group_list(question):
        from .conditions import kind_allowed

        return [k["key"] for k in question.kinds if kind_allowed(k["key"], request)]
    from disclosures.models import KeyMaterial, Pollutant

    if question.key == POLLUTANTS:
        ids = Pollutant.objects.filter(section__period_id=request.period_id, section__topic_code="E2").values_list("id", flat=True)
        return [pollutant_part(i) for i in ids]
    ids = KeyMaterial.objects.filter(section__period_id=request.period_id, section__topic_code="E5").values_list("id", flat=True)
    return [SEP.join((material_part(i), p)) for i in ids for p in MATERIAL_PARTS]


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


def is_matrix_question(question) -> bool:
    """Step 69: a question whose kinds are every combination of two axes (catalogue 'axes'): shown as a matrix, the
    first axis as columns and the second as rows, as in the Excel formats (gender x contract, hazardousness x
    treatment). Kinds from a group list (key materials, pollutants) stay a list. One evidence covers the block."""
    kinds = question.kinds or []
    return len(kinds) > 1 and all(len(k.get("parts") or []) == 2 for k in kinds)


def parts(kind: str) -> list:
    return kind.split(SEP) if kind else []


def label(kind: str) -> str:
    """'Hazardous · Recycling' from 'hazardous.recycling': the text of each part from the language file."""
    from core.texts import t

    out = []
    for p in parts(kind):
        mid = material_id(p)
        pid = pollutant_id(p)
        if pid is not None:
            from disclosures.models import Pollutant

            found = Pollutant.objects.filter(pk=pid).values_list("name", "medium").first()
            out.append(f"{found[0]} ({t(f'disclosures.pollutants.medium.{found[1]}')})" if found else p)
        elif mid is None:
            out.append(t(f"kind.{p}"))
        else:
            from disclosures.models import KeyMaterial

            out.append(KeyMaterial.objects.filter(pk=mid).values_list("name", flat=True).first() or p)
    return " · ".join(out)
