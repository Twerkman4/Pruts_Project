"""Energy mix for ESRS E1-7 (SPEC 5.6, owner decision of 10 December 2026). Deterministic code, exact decimals.

Input: the energy lines of a calculation run. Purchased electricity with guarantees of origin is renewable; the rest
follows the share of renewable, nuclear and fossil sources in the AIB residual mix of the country. Where the tool has no
source for the split (no residual mix, the supplier's own mix, district heat, other fuel, or no energy factor), the line
is listed as open and is not guessed.
"""

import json
from dataclasses import dataclass, field
from decimal import Decimal
from functools import lru_cache

from factors.extract import AIB_COMPOSITION_MAP, extract_path

from .engine import EXPORTED_PRODUCTION, NON_RENEWABLE_PRODUCTION, q

PETROLEUM = {"heating_oil", "lpg", "diesel", "petrol"}  # crude oil and petroleum products
COAL = "coal"  # E1-7_05 (only for groups in high climate impact sectors, step 58)
OTHER_FOSSIL = "other_fossil_fuel"  # E1-7_08 (the same)
HUNDRED = Decimal("100")

# The datapoint each total answers (EFRAG list, ESRS E1-7).
DATAPOINTS = {
    "total": "ESRS26_E1-7_01",
    "fossil": "ESRS26_E1-7_02",
    "nuclear": "ESRS26_E1-7_03",
    "renewable": "ESRS26_E1-7_04",
    "coal": "ESRS26_E1-7_05",
    "petroleum": "ESRS26_E1-7_06",
    "natural_gas": "ESRS26_E1-7_07",
    "other_fossil": "ESRS26_E1-7_08",
    "purchased_fossil": "ESRS26_E1-7_09",
    "non_renewable_production": "ESRS26_E1-7_10",
    "renewable_production": "ESRS26_E1-7_11",
}


@dataclass(frozen=True)
class LineIn:
    carrier: str
    mwh: Decimal | None
    renewable_mwh: Decimal
    status: str
    country: str
    has_supplier_factor: bool = False


@dataclass
class Mix:
    totals: dict = field(default_factory=lambda: {k: Decimal("0") for k in DATAPOINTS})
    open: list = field(default_factory=list)  # (reason, carrier, mwh or None)


@lru_cache(maxsize=1)
def residual_mixes():
    data = json.loads(extract_path(AIB_COMPOSITION_MAP).read_text(encoding="utf-8"))
    mixes = {c: {k: Decimal(v) for k, v in shares.items()} for c, shares in data["residual_mix_percent"].items()}
    return mixes, f'{data["name"]} {data["version"]}'


def calculate(lines, mixes=None) -> Mix:
    mixes = residual_mixes()[0] if mixes is None else mixes
    mix = Mix()
    t = mix.totals
    for line in lines:
        if line.status != "ok" or line.mwh is None:
            mix.open.append(("factor_missing", line.carrier, line.mwh))
            continue
        if line.carrier == NON_RENEWABLE_PRODUCTION:  # production only: the fuel is already in the total (step 57)
            t["non_renewable_production"] += line.mwh
            continue
        if line.carrier == EXPORTED_PRODUCTION:  # sold or fed into the grid: production only, not consumption (step 64)
            t["renewable_production"] += line.mwh
            continue
        t["total"] += line.mwh
        if line.carrier == "natural_gas":
            t["natural_gas"] += line.mwh
            t["fossil"] += line.mwh
        elif line.carrier == COAL:
            t["coal"] += line.mwh
            t["fossil"] += line.mwh
        elif line.carrier == OTHER_FOSSIL:
            t["other_fossil"] += line.mwh
            t["fossil"] += line.mwh
        elif line.carrier in PETROLEUM:
            t["petroleum"] += line.mwh
            t["fossil"] += line.mwh
        elif line.carrier == "own_generation":
            t["renewable"] += line.mwh
            t["renewable_production"] += line.mwh
        elif line.carrier == "electricity":
            t["renewable"] += line.renewable_mwh  # guarantees of origin
            rest = line.mwh - line.renewable_mwh
            if rest <= 0:
                continue
            if line.has_supplier_factor:
                mix.open.append(("supplier_mix", line.carrier, rest))
            elif line.country not in mixes:
                mix.open.append(("no_residual_mix", line.carrier, rest))
            else:
                shares = mixes[line.country]
                t["renewable"] += rest * shares["renewable"] / HUNDRED
                t["nuclear"] += rest * shares["nuclear"] / HUNDRED
                t["purchased_fossil"] += rest * shares["fossil"] / HUNDRED
                t["fossil"] += rest * shares["fossil"] / HUNDRED
        elif line.carrier == "heat":
            mix.open.append(("heat_source", line.carrier, line.mwh))
        elif line.carrier == "cooling":
            mix.open.append(("cooling_source", line.carrier, line.mwh))
        else:
            mix.open.append(("unknown_source", line.carrier, line.mwh))
    mix.totals = {k: q(v) for k, v in t.items()}
    return mix


def supplier_sites(run):
    """Sites with an own supplier emission factor (question E1_9) in the data request of the run."""
    from datarequests.models import Answer, AnswerLabel

    return frozenset(
        Answer.objects.filter(requested_question__request=run.data_request, requested_question__question__key="E1_9",
                              value__isnull=False).exclude(label=AnswerLabel.NOT_APPLICABLE).values_list("site_id", flat=True)
    )


def lines_of(rows, supplier_site_ids):
    """Stored energy rows as input lines, with the country of the site (or entity)."""
    return [
        LineIn(carrier=r.carrier, mwh=r.mwh, renewable_mwh=r.renewable_mwh, status=r.status,
               country=r.site.country if r.site_id else r.entity.country, has_supplier_factor=r.site_id in supplier_site_ids)
        for r in rows
    ]


def lines_of_run(run, entity=None):
    """The energy lines of a stored run, with the country of the site (or entity) and whether the site has a supplier
    factor (question E1_9)."""
    rows = run.energy.select_related("site", "entity")
    if entity is not None:
        rows = rows.filter(entity=entity)
    return lines_of(rows, supplier_sites(run))
