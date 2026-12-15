"""All ESRS datapoints from the reference file reference/esrs-datapoints-2026-1563.json. Never from memory.

The file is built by reference/tools/build_esrs_catalogue.py from the official regulation and the EFRAG datapoint list.
"""

import hashlib
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from django.conf import settings

FILE = "esrs-datapoints-2026-1563.json"


@dataclass(frozen=True)
class Catalogue:
    sha256: str
    data: dict

    @property
    def topics(self):
        return self.data["topics"]

    @property
    def datapoints(self):
        return self.data["datapoints"]

    def datapoint(self, datapoint_id):
        for d in self.data["datapoints"]:
            if d["id"] == datapoint_id:
                return d
        raise KeyError(datapoint_id)

    def paragraph(self, key):
        return self.data["paragraphs"][key]


@lru_cache(maxsize=1)
def load() -> Catalogue:
    raw = (Path(settings.REPO_DIR) / "reference" / FILE).read_bytes()
    return Catalogue(sha256=hashlib.sha256(raw).hexdigest(), data=json.loads(raw.decode("utf-8")))


# Where the tool asks for or calculates a datapoint. A choice of the tool, not ESRS text. A datapoint that is not here
# is "not yet in the tool". Only datapoints that the tool really fills are listed.
CALCULATED = {  # Energy and emissions (E1-7, E1-8): calculated from the data request
    "ESRS26_E1-7_01": "calc",
    "ESRS26_E1-7_05": "calc",  # coal, only when the group is in a high climate impact sector (step 58)
    "ESRS26_E1-7_08": "calc",  # other fossil fuel, the same
    "ESRS26_E1-7_02": "calc",  # E1-7 split: calculations/energy_mix.py (AIB residual mix, owner decision 10 Dec 2026)
    "ESRS26_E1-7_03": "calc",
    "ESRS26_E1-7_04": "calc",
    "ESRS26_E1-7_06": "calc",
    "ESRS26_E1-7_07": "calc",
    "ESRS26_E1-7_09": "calc",
    "ESRS26_E1-7_10": "calc",  # non-renewable own production from E1_11 (step 57)
    "ESRS26_E1-7_11": "calc",
    "ESRS26_E1-8_01": "calc",
    "ESRS26_E1-8_03": "calc",
    "ESRS26_E1-8_04": "calc",
    "ESRS26_E1-8_05": "calc",
    "ESRS26_E1-8_06": "calc",  # biogenic CO2 from the fuel answers x biogenic factor (step 58)
    # Own workforce (step 27): counts from the entities (S1_1 to S1_7), totals and percentages by calculations/workforce.py
    **{f"ESRS26_S1-5_{n:02d}": "calc" for n in range(1, 7)},
    "ESRS26_S1-6_01": "calc",
    "ESRS26_S1-7_01": "calc",
    "ESRS26_S1-7_05": "calc",
    **{f"ESRS26_S1-7_{n:02d}": "calc" for n in (2, 3, 4)},  # split by the owner's EEA list (step 27f)
    # Own workforce part 2 (step 27b): counts from the entities (S1_8 to S1_23) and the group's counts of top management;
    # shares, rates, the gender pay gap and fines in EUR by calculations/working_conditions.py
    "ESRS26_S1-8_02": "calc",
    "ESRS26_S1-9_03": "calc",
    "ESRS26_S1-11_01": "calc",
    "ESRS26_S1-12_01": "calc",
    "ESRS26_S1-12_02": "calc",
    **{f"ESRS26_S1-13_{n:02d}": "calc" for n in range(1, 8)},
    "ESRS26_S1-14_01": "calc",
    "ESRS26_S1-15_01": "calc",
    **{f"ESRS26_S1-16_{n:02d}": "calc" for n in range(1, 4)},
    # Business conduct (step 28b): counts and amounts from the entities (G1_1 to G1_5); totals in EUR and the
    # percentage of invoices paid within standard terms by calculations/business_conduct.py
    "ESRS26_G1-4_01": "calc",
    "ESRS26_G1-4_02": "calc",
    "ESRS26_G1-5_01": "calc",
    "ESRS26_G1-6_04": "calc",
    "ESRS26_G1-6_05": "calc",
}


# E1-6 values by scope and as intensity: the target screen asks the metric (absolute or intensity), the scopes, the
# scope 2 method and the baseline, milestone and target values; together these give the datapoint.
COVERED_BY_TARGETS = {f"ESRS26_E1-6_{n:02d}" for n in (2, 5, 6, 7, 8, 9, 10, 13)}

# Datapoints the group answers on the topic's answer page (SPEC 5.6). A choice of the tool, not ESRS text.
GROUP_ASKED = (
    {"ESRS26_E1-8_02"}
    | {f"ESRS26_E1-9_{n:02d}" for n in range(1, 11)}
    | {f"ESRS26_E1-10_{n:02d}" for n in range(1, 3)}
    | {f"ESRS26_E1-11_{n:02d}" for n in range(1, 15)}
)

# How the answer page asks a datapoint, by EFRAG data type: (kind, unit). Text, or an exact number in a fixed unit.
KINDS = {
    "narrative": ("text", ""), "semi-narrative": ("text", ""), "semi-narrative, narrative": ("text", ""), "**": ("text", ""),
    "percent": ("number", "percent"), "monetary": ("number", "eur"), "ghgemissions": ("number", "tco2e"),
    "mass": ("number", "tonnes"), "energy": ("number", "mwh"), "volume": ("number", "m3"), "integer": ("number", "count"),
    "decimal": ("number", "decimal"), "gYear": ("number", "year"), "gyear": ("number", "year"),
    "narrative, monetary": ("number_text", "eur"), "semi-narrative, monetary": ("number_text", "eur"),
    "narrative, decimal": ("number_text", "decimal"),
}
TIME_HORIZONS = ("short", "medium", "long")


def ask_of(datapoint):
    """(kind, unit, parts) for the answer page. Parts are the time horizons when the list says they 'shall' be given."""
    kind, unit = KINDS.get(datapoint["data_type"], ("text", ""))
    parts = TIME_HORIZONS if datapoint["disaggregation"].startswith("Time horizon*") else ("",)
    return kind, unit, parts


# "in accordance with GDR-P/A/T" (E1-4 to E1-6, E2-1 to E2-3, ...): the policies, actions and targets screens of the
# group disclosures of each topic (step 22)
COVERED_BY_ITEMS = {f"ESRS26_{topic}.GDR-{x}" for topic in ("E1", "E2", "E3", "E4", "E5", "S1", "S2", "S3", "S4", "G1") for x in "PAT"}


def where_in_tool(datapoint_id):
    """'disclosures', 'group', 'calc' or '' (not yet in the tool)."""
    from disclosures.structure import all_referenced_ids

    if datapoint_id in all_referenced_ids() or datapoint_id in COVERED_BY_ITEMS or datapoint_id in COVERED_BY_TARGETS:
        return "disclosures"
    if datapoint_id in GROUP_ASKED:
        return "group"
    if datapoint_id in CALCULATED:
        return CALCULATED[datapoint_id]
    return "calc" if datapoint_id in _fact_datapoints() else ""


@lru_cache(maxsize=1)
def _fact_datapoints() -> frozenset:
    """Datapoints of the facts layer: entity answers and the calculations on them (step 60). Before step 60 the
    overview missed E2-4, E2-5, E3-4, E5-4 and E5-5, which the tool does hold."""
    from facts.mapping import all_datapoints

    return frozenset(all_datapoints())
