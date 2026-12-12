"""The pollutants of Annex II of Regulation (EU) 2024/1244 (IEPR), from reference/e2-iepr-annex-ii.json (step 30a).

The file comes from the owner's Excel list of 11 December 2026 and says itself that it is not yet checked against the
official text (status 'draft_unverified'). The tool shows that status wherever the list is used. Only the names, CAS
numbers and the media (air, water, soil) of each row are used; the thresholds are not used by the tool."""

import hashlib
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

FILE = Path(__file__).resolve().parents[2] / "reference" / "e2-iepr-annex-ii.json"
MEDIA = ("air", "water", "soil")
# The sub-topic of each medium (ESRS 1 Appendix A): a pollutant can only be chosen when its medium is material.
MEDIUM_SUB_TOPIC = {"air": "E2.1", "water": "E2.2", "soil": "E2.3"}


@dataclass(frozen=True)
class AnnexII:
    sha256: str
    data: dict

    @property
    def verified(self):
        return self.data["status"] == "verified"

    @property
    def rows(self):
        return {p["row"]: p for p in self.data["pollutants"]}

    def for_medium(self, medium):
        return [p for p in self.data["pollutants"] if medium in p["media"]]


@lru_cache(maxsize=1)
def load() -> AnnexII:
    raw = FILE.read_bytes()
    return AnnexII(sha256=hashlib.sha256(raw).hexdigest(), data=json.loads(raw.decode("utf-8")))


# The SVHC hazard classes of REACH Article 57 (step 30b), from reference/e2-svhc-hazard-classes.json: the owner's file of
# 11 December 2026, also 'draft_unverified'. The tool uses the ids and names only, to split the SVHC of E2-5 per main
# hazard class (UD2). The ids in the tool are the file's ids in lower case (svhc01 to svhc09).
SVHC_FILE = Path(__file__).resolve().parents[2] / "reference" / "e2-svhc-hazard-classes.json"


@dataclass(frozen=True)
class HazardClasses:
    sha256: str
    data: dict

    @property
    def verified(self):
        return self.data["status"] == "verified"

    @property
    def ids(self):
        return [h["id"].lower() for h in self.data["hazard_classes"]]


@lru_cache(maxsize=1)
def hazard_classes() -> HazardClasses:
    raw = SVHC_FILE.read_bytes()
    return HazardClasses(sha256=hashlib.sha256(raw).hexdigest(), data=json.loads(raw.decode("utf-8")))
