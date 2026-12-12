"""EEA countries (European Economic Area: EU-27, Iceland, Liechtenstein, Norway), from the owner's reference list
reference/lists/eea-countries-2026-12-11.json (built from the owner's Excel file by reference/tools/build_eea_list.py).
No external link (owner, 11 December 2026). Keys are ISO 3166-1 alpha-2 codes, as in the entity details."""

import json
from functools import lru_cache
from pathlib import Path

from django.conf import settings

FILE = Path("reference") / "lists" / "eea-countries-2026-12-11.json"


@lru_cache(maxsize=1)
def countries() -> frozenset:
    data = json.loads((Path(settings.REPO_DIR) / FILE).read_text(encoding="utf-8"))
    return frozenset(c["iso_alpha2"] for c in data["countries"])


def is_eea(country) -> bool:
    return (country or "").upper() in countries()
