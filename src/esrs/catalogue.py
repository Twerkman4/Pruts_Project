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
    "ESRS26_E1-7_04": "calc",
    "ESRS26_E1-7_07": "calc",
    "ESRS26_E1-8_01": "calc",
    "ESRS26_E1-8_03": "calc",
    "ESRS26_E1-8_04": "calc",
    "ESRS26_E1-8_05": "calc",
}


# E1-4, E1-5 and E1-6 "in accordance with GDR-P/A/T": the policies, actions and targets screens of the E1 disclosures
COVERED_BY_ITEMS = {"ESRS26_E1.GDR-P", "ESRS26_E1.GDR-A", "ESRS26_E1.GDR-T"}


def where_in_tool(datapoint_id):
    """'disclosures', 'calc' or '' (not yet in the tool)."""
    from disclosures.structure import all_referenced_ids

    if datapoint_id in all_referenced_ids() or datapoint_id in COVERED_BY_ITEMS:
        return "disclosures"
    return CALCULATED.get(datapoint_id, "")
