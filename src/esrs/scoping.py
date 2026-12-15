"""Scoping status of each ESRS datapoint (SPEC 5.6, step 60). A choice of the tool, read from what it already holds.

- entity: the entities deliver the data in their grid (or the tool calculates it from their data).
- group: only the group fills it in (group disclosures, group answers, lists of the group). Entities never see it.
- excluded: the group admin left it out because of a phase-in, with a reason (PhaseInChoice). Entities are no longer
  asked for it (datarequests.conditions).
- out_of_scope: the owner decided that the tool does not cover it (SPEC 9: SBM-1 to SBM-3).
- none: not yet in the tool.

Nothing here is stored: the status follows from the catalogue, the code that maps questions to datapoints and the
phase-in choices of the period.
"""

from functools import lru_cache

from . import catalogue

ENTITY, GROUP, EXCLUDED, OUT_OF_SCOPE, NONE = "entity", "group", "excluded", "out_of_scope", "none"
STATUSES = (ENTITY, GROUP, EXCLUDED, OUT_OF_SCOPE, NONE)

# Disclosure requirements that the owner keeps out of the tool (SPEC 9, decision 10 December 2026).
OUT_OF_SCOPE_DRS = ("SBM-1", "SBM-2", "SBM-3")

# Datapoints of the facts layer that come from the group, not from the entities: the description of the key materials
# and the key products (E5, the group's lists), the top management counts and the pay amounts (S1, group answers) and
# the days of the supplier categories (G1, the group's list).
GROUP_SOURCED = frozenset({
    "ESRS26_E5-4_01", "ESRS26_E5-5_01", "ESRS26_E5-5_02", "ESRS26_E5-5_03", "ESRS26_E5-5_04",
    "ESRS26_S1-8_02", "ESRS26_S1-15_01", "ESRS26_G1-6_02", "ESRS26_G1-6_03",
})


@lru_cache(maxsize=1)
def entity_datapoints() -> frozenset:
    """Datapoints that the entities deliver, directly or as the input of a calculation."""
    from facts import mapping

    return frozenset(mapping.all_datapoints()) - GROUP_SOURCED


@lru_cache(maxsize=1)
def question_datapoints() -> dict:
    """Question key -> the datapoints that its answers feed (facts layer). Used to stop asking a question when every
    datapoint it feeds is left out (datarequests.conditions)."""
    from facts import mapping

    out = {}
    for key, datapoint in mapping.QUESTION_DATAPOINT.items():
        out.setdefault(key, set()).add(datapoint)
    for (key, _kind), datapoint in mapping.QUESTION_KIND_DATAPOINT.items():
        out.setdefault(key, set()).add(datapoint)
    for key, datapoints in (("E2_1", mapping.POLLUTANT_MEDIUM_DATAPOINT.values()),
                            ("E5_3", mapping.MATERIAL_PART_DATAPOINT.values())):
        out.setdefault(key, set()).update(datapoints)
    return {key: frozenset(ids) for key, ids in out.items()}


def status(datapoint: dict, omitted: bool) -> str:
    if omitted:
        return EXCLUDED
    if datapoint["dr"] in OUT_OF_SCOPE_DRS:
        return OUT_OF_SCOPE
    if datapoint["id"] in entity_datapoints():
        return ENTITY
    if catalogue.where_in_tool(datapoint["id"]):
        return GROUP
    return NONE


def question_excluded(question_key: str, omitted: set) -> bool:
    """True when every datapoint that the question feeds is left out by the group for the period."""
    ids = question_datapoints().get(question_key)
    return bool(ids) and bool(omitted) and ids <= omitted
