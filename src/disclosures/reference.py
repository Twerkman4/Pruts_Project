"""Reads ESRS E1 and ESRS 2 GDR datapoints from the official reference file. Never from memory.

The file is part of the repository and does not change at run time. Its sha256 is stored with each section.
"""

import hashlib
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from django.conf import settings

FILES = {"Delegated Regulation (EU) 2026/1563": "esrs-e1-gdr-2026-1563.json"}


@dataclass(frozen=True)
class Reference:
    esrs_version: str
    sha256: str
    data: dict

    @property
    def datapoints(self):
        return {d["id"]: d for d in self.data["datapoints"]}

    def datapoint(self, datapoint_id):
        """From this file (E1 and ESRS 2 GDR), else from the official datapoint catalogue (E2 to E5; step 23)."""
        if datapoint_id in self.datapoints:
            return self.datapoints[datapoint_id]
        from esrs.catalogue import load as load_catalogue

        found = load_catalogue().datapoint(datapoint_id)
        if found is None:
            raise KeyError(datapoint_id)
        return found

    def paragraph(self, key):
        if key in self.data["paragraphs"]:
            return self.data["paragraphs"][key]
        from esrs.catalogue import load as load_catalogue

        return load_catalogue().paragraph(key)

    def title(self, code):
        for item in self.data["disclosure_requirements"] + self.data["general_requirements"]:
            if item["code"] == code:
                return item["title"]
        raise KeyError(code)


class NoReference(LookupError):
    """There is no reference file for this ESRS version."""


@lru_cache(maxsize=4)
def load(esrs_version) -> Reference:
    name = FILES.get(esrs_version)
    if name is None:
        raise NoReference(esrs_version)
    raw = (Path(settings.REPO_DIR) / "reference" / name).read_bytes()
    data = json.loads(raw.decode("utf-8"))
    if data["esrs_version"] != esrs_version:
        raise NoReference(esrs_version)
    return Reference(esrs_version=esrs_version, sha256=hashlib.sha256(raw).hexdigest(), data=data)


def for_period(period) -> Reference:
    return load(period.esrs_version)
