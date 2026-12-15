"""Accordion groups of the input grid (step 65).

E1 has groups that the tool chose to keep a long energy list readable (not ESRS text). Every other theme is grouped by
disclosure requirement, with the code and the official title from `reference/esrs-datapoints-2026-1563.json`
(for example "S1-5 Characteristics of the undertaking's employees"). Nothing is written from memory."""

import re

GROUPS = {
    "E1": [
        ("electricity", ["E1_1", "E1_2", "E1_12", "E1_9"]),
        ("fuels", ["E1_3", "E1_4"]),
        ("heat", ["E1_5", "E1_10"]),
        ("generation", ["E1_6", "E1_13", "E1_11"]),
        ("vehicles", ["E1_7", "E1_8"]),
    ],
}


def _dr_code(question) -> str:
    refs = question.esrs_references or []
    return refs[0].replace("ESRS 2 ", "").replace("ESRS2", "").strip() if refs else ""


def group_of(topic, question) -> str:
    """The group name: a tool group for E1, otherwise the disclosure requirement code of the question."""
    for name, keys in GROUPS.get(topic, []):
        if question.key in keys:
            return name
    return _dr_code(question) or "other"


def group_order(topic, name):
    names = [n for n, _ in GROUPS.get(topic, [])]
    if name in names:
        return (names.index(name),)
    numbers = tuple(int(n) for n in re.findall(r"\d+", name))
    return (len(names),) + numbers


def dr_title(code) -> str:
    """The official English title of a disclosure requirement, from the reference file."""
    from esrs.catalogue import load

    for topic in load().topics:
        for dr in topic["disclosure_requirements"]:
            if dr["code"] == code:
                return dr["title"]
    return ""


def codes_of(rows) -> list[str]:
    """The disclosure requirement codes behind the questions of a group, in order (shown next to a tool group)."""
    found = []
    for row in rows:
        for ref in row.question.esrs_references or []:
            code = ref.replace("ESRS 2 ", "").strip()
            if code not in found:
                found.append(code)
    return sorted(found, key=lambda c: tuple(int(n) for n in re.findall(r"\d+", c)))
