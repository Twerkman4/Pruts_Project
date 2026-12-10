"""Deterministic emission and energy calculation (SPEC 6). No database, no AI: plain Decimal arithmetic.

Input: answers of one data request and the released factors. Output: one result line per answer and method,
and one energy line per answer. A line without a factor gets status 'factor_missing' and no value.
"""

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

PLACES = Decimal("0.000000000001")  # results are stored with 12 decimals (rounded half up)
KWH_PER_MWH = Decimal("1000")
MJ_PER_MWH = Decimal("3600")
GJ_PER_MWH = Decimal("3.6")
G_PER_KG = Decimal("1000")


def q(value: Decimal) -> Decimal:
    return value.quantize(PLACES, rounding=ROUND_HALF_UP)


# Question keys and kinds -> what they are ---------------------------------------------------------------------

STATIONARY_FUELS = {  # E4 kinds and E3
    "natural_gas": "fuel.natural_gas",
    "lpg": "fuel.lpg",
    "diesel": "fuel.diesel",
    "heating_oil": None,  # not in the CO2emissiefactoren.nl list: TODO, owner decides on a source
    "other_fuel": None,
}
MOBILE_FUELS = {"diesel": "fuel.diesel", "petrol": "fuel.petrol"}
REFRIGERANTS = {
    "r32": "refrigerant.r32",
    "r134a": "refrigerant.r134a",
    "r404a": "refrigerant.r404a",
    "r407c": "refrigerant.r407c",
    "r410a": "refrigerant.r410a",
    "r1234yf": "refrigerant.r1234yf",
    "other_refrigerant": None,
}
NO_RESIDUAL_MIX = {"NL"}  # AIB: all consumption tracked with guarantees of origin; the tool uses 'untracked' (grey) electricity


@dataclass(frozen=True)
class AnswerIn:
    id: int
    entity_id: int
    site_id: int | None
    country: str  # of the site, or of the entity for entity-level questions
    key: str
    kind: str
    value: Decimal | None
    unit: str
    label: str


@dataclass(frozen=True)
class FactorIn:
    id: int
    code: str
    location: str
    value: Decimal
    unit: str
    source: str
    basis: str
    mj_per_unit: Decimal | None = None


@dataclass
class EmissionLine:
    answer_id: int
    entity_id: int
    site_id: int | None
    scope: int
    category: str
    method: str  # direct (scope 1), location_based, market_based
    quantity: Decimal
    unit: str
    factor_id: int | None = None
    factor_value: Decimal | None = None
    factor_unit: str = ""
    factor_source: str = ""
    factor_basis: str = ""
    kg_co2e: Decimal | None = None
    status: str = "ok"
    data_quality: str = ""


@dataclass
class EnergyLine:
    answer_id: int
    entity_id: int
    site_id: int | None
    carrier: str
    quantity: Decimal
    unit: str
    mwh: Decimal | None
    renewable_mwh: Decimal = Decimal("0")
    status: str = "ok"


@dataclass
class Result:
    emissions: list = field(default_factory=list)
    energy: list = field(default_factory=list)


DATA_QUALITY = {"measured": "calculated_from_quantity", "estimated": "estimated_quantity"}


class Factors:
    def __init__(self, factors):
        self._by = {}
        for f in factors:
            if (f.code, f.location) in self._by:
                raise ValueError(f"Two factors for {f.code} {f.location}")
            self._by[(f.code, f.location)] = f

    def find(self, code, country):
        """A factor for this country, or a factor that applies to every country (empty location)."""
        if code is None:
            return None
        return self._by.get((code, country)) or self._by.get((code, ""))


def _line(answer, scope, category, method, quantity, unit, factor, **extra):
    line = EmissionLine(
        answer_id=answer.id,
        entity_id=answer.entity_id,
        site_id=answer.site_id,
        scope=scope,
        category=category,
        method=method,
        quantity=quantity,
        unit=unit,
        data_quality=DATA_QUALITY[answer.label],
        **extra,
    )
    if factor is None:
        line.status = "factor_missing"
        return line
    if factor.unit != unit:
        line.status = "unit_mismatch"
        return line
    line.factor_id = factor.id
    line.factor_value = factor.value
    line.factor_unit = f"kg CO2e/{factor.unit}" if factor.basis != "direct CO2 only" else f"kg CO2/{factor.unit}"
    line.factor_source = factor.source
    line.factor_basis = factor.basis
    line.kg_co2e = q(quantity * factor.value)
    return line


def _fuel_energy(answer, carrier, factor):
    mwh = None
    status = "factor_missing"
    if factor is not None and factor.mj_per_unit is not None and factor.unit == answer.unit:
        mwh = q(answer.value * factor.mj_per_unit / MJ_PER_MWH)
        status = "ok"
    return EnergyLine(answer.id, answer.entity_id, answer.site_id, carrier, answer.value, answer.unit, mwh, Decimal("0"), status)


def calculate(answers, factors) -> Result:
    factors = Factors(factors)
    result = Result()
    usable = [a for a in answers if a.label in DATA_QUALITY and a.value is not None]
    by_site = {}
    for a in usable:
        by_site.setdefault((a.key, a.site_id), []).append(a)

    for a in usable:
        if a.key == "E3":
            f = factors.find(STATIONARY_FUELS["natural_gas"], a.country)
            result.emissions.append(_line(a, 1, "stationary_combustion", "direct", a.value, a.unit, f))
            result.energy.append(_fuel_energy(a, "natural_gas", f))
        elif a.key == "E4":
            f = factors.find(STATIONARY_FUELS.get(a.kind), a.country)
            result.emissions.append(_line(a, 1, "stationary_combustion", "direct", a.value, a.unit, f))
            result.energy.append(_fuel_energy(a, a.kind, f))
        elif a.key == "E7" and a.kind in MOBILE_FUELS:
            f = factors.find(MOBILE_FUELS[a.kind], a.country)
            result.emissions.append(_line(a, 1, "mobile_combustion", "direct", a.value, a.unit, f))
            result.energy.append(_fuel_energy(a, a.kind, f))
        elif a.key == "E7" and a.kind == "ev_electricity":
            loc = factors.find("electricity.location", a.country)
            result.emissions.append(_line(a, 2, "purchased_electricity", "location_based", a.value, a.unit, loc))
            result.emissions.append(_line(a, 2, "purchased_electricity", "market_based", a.value, a.unit, _residual(factors, a.country)))
            result.energy.append(EnergyLine(a.id, a.entity_id, a.site_id, "electricity", a.value, a.unit, q(a.value / KWH_PER_MWH)))
        elif a.key == "E8":
            f = factors.find(REFRIGERANTS.get(a.kind), a.country)
            result.emissions.append(_line(a, 1, "fugitive", "direct", a.value, a.unit, f))
        elif a.key == "E5":
            f = factors.find("heat.district", a.country)
            result.emissions.append(_line(a, 2, "purchased_heat", "location_based", a.value, a.unit, f))
            result.emissions.append(_line(a, 2, "purchased_heat", "market_based", a.value, a.unit, f))
            result.energy.append(EnergyLine(a.id, a.entity_id, a.site_id, "heat", a.value, a.unit, q(a.value / GJ_PER_MWH)))
        elif a.key == "E6":
            mwh = q(a.value / KWH_PER_MWH)
            result.energy.append(EnergyLine(a.id, a.entity_id, a.site_id, "own_generation", a.value, a.unit, mwh, mwh))
        elif a.key == "E1":
            _electricity(a, by_site, factors, result)
    return result


def _residual(factors, country):
    code = "electricity.untracked" if country in NO_RESIDUAL_MIX else "electricity.residual_mix"
    return factors.find(code, country)


def _electricity(a, by_site, factors, result):
    """Purchased electricity of one site: location-based on all kWh; market-based split into kWh with guarantees
    of origin (factor 0) and the rest (supplier factor from E9, else residual mix). One line per part, no double counting."""
    loc = factors.find("electricity.location", a.country)
    result.emissions.append(_line(a, 2, "purchased_electricity", "location_based", a.value, a.unit, loc))
    goo_answers = by_site.get(("E2", a.site_id), [])
    goo = sum((g.value for g in goo_answers), Decimal("0"))
    renewable = min(goo, a.value)
    result.energy.append(EnergyLine(a.id, a.entity_id, a.site_id, "electricity", a.value, a.unit, q(a.value / KWH_PER_MWH), q(renewable / KWH_PER_MWH)))
    if goo > a.value:
        line = EmissionLine(a.id, a.entity_id, a.site_id, 2, "purchased_electricity", "market_based", a.value, a.unit,
                            status="goo_exceeds", data_quality=DATA_QUALITY[a.label])
        result.emissions.append(line)
        return
    for g in goo_answers:
        line = EmissionLine(g.id, g.entity_id, g.site_id, 2, "purchased_electricity", "market_based", g.value, g.unit,
                            factor_value=Decimal("0"), factor_unit="kg CO2e/kWh", factor_source="guarantees_of_origin",
                            kg_co2e=q(Decimal("0")), data_quality=DATA_QUALITY[g.label])
        result.emissions.append(line)
    rest = a.value - goo
    if rest == 0:
        return
    supplier = by_site.get(("E9", a.site_id), [])
    if supplier:
        s = supplier[0]
        line = EmissionLine(a.id, a.entity_id, a.site_id, 2, "purchased_electricity", "market_based", rest, a.unit,
                            factor_value=s.value, factor_unit="kg CO2e/kWh", factor_source="supplier_factor",
                            factor_basis=f"answer:{s.id}", kg_co2e=q(rest * s.value), data_quality=DATA_QUALITY[a.label])
        result.emissions.append(line)
        return
    result.emissions.append(_line(a, 2, "purchased_electricity", "market_based", rest, a.unit, _residual(factors, a.country)))


def totals(lines):
    """Sum of kg CO2e per (scope, method) for lines with status ok."""
    out = {}
    for line in lines:
        if line.status == "ok" and line.kg_co2e is not None:
            key = (line.scope, line.method)
            out[key] = out.get(key, Decimal("0")) + line.kg_co2e
    return out
