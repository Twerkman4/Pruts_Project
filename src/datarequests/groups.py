"""Accordion groups of the input grid (step 65). A group is a choice of the tool to keep a long list readable; it is
not ESRS text. A question that is not listed falls into the group "other" of its topic."""

GROUPS = {
    "ESRS2": [("nace", ["P2"])],
    "E1": [
        ("electricity", ["E1_1", "E1_2", "E1_12", "E1_9"]),
        ("fuels", ["E1_3", "E1_4"]),
        ("heat", ["E1_5", "E1_10"]),
        ("generation", ["E1_6", "E1_13", "E1_11"]),
        ("vehicles", ["E1_7", "E1_8"]),
    ],
    "E5": [("materials", ["E5_3"]), ("waste", ["E5_1", "E5_2"])],
    "S1": [
        ("headcount", [f"S1_{n}" for n in range(1, 6)]),
        ("bargaining", ["S1_6", "S1_7"]),
        ("pay", ["S1_8", "S1_9", "S1_19", "S1_20"]),
        ("training", ["S1_10", "S1_11"]),
        ("safety", [f"S1_{n}" for n in range(12, 19)]),
        ("incidents", ["S1_21", "S1_22", "S1_23"]),
    ],
}


def group_of(topic, question_key) -> str:
    for name, keys in GROUPS.get(topic, []):
        if question_key in keys:
            return name
    return "other"


def group_order(topic, name) -> int:
    names = [n for n, _ in GROUPS.get(topic, [])]
    return names.index(name) if name in names else len(names)
