"""Deterministic emission and energy calculation (SPEC 6). No database, no AI: plain Decimal arithmetic.

Input: answers of one data request, scope 3 amounts and the released factors. Output: one result line per answer
(or amount) and method, and one energy line per answer. A line without a factor gets status 'factor_missing' and no value.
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

STATIONARY_FUELS = {  # E1_4 kinds and E1_3
    "natural_gas": "fuel.natural_gas",
    "lpg": "fuel.lpg",
    "diesel": "fuel.diesel",
    "heating_oil": None,  # not in the CO2emissiefactoren.nl list: TODO, owner decides on a source
    "other_fuel": None,
    "coal": None,  # in the file (kg), but not in the loaded library version: TODO, owner decides (step 58)
    "other_fossil_fuel": None,  # no uniform factor: TODO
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
# Scope 3 category 3: well-to-tank (upstream) emissions of the fuel and energy answers. (question key, kind) -> factor code
WELL_TO_TANK = {
    ("E1_3", ""): "wtt.natural_gas",
    ("E1_4", "natural_gas"): "wtt.natural_gas",
    ("E1_4", "lpg"): "wtt.lpg",
    ("E1_4", "diesel"): "wtt.diesel",
    ("E1_4", "heating_oil"): None,  # no source yet: TODO, as in scope 1
    ("E1_4", "other_fuel"): None,
    ("E1_7", "diesel"): "wtt.diesel",
    ("E1_7", "petrol"): "wtt.petrol",
    ("E1_7", "ev_electricity"): "wtt.electricity",
    ("E1_1", ""): "wtt.electricity",
    ("E1_5", ""): "wtt.heat",
}
SPEND_DATA_QUALITY = "estimated_spend_based"
# Electricity made on site from non-renewable sources (E1_11): energy production, not consumption (step 57).
NON_RENEWABLE_PRODUCTION = "own_generation_non_renewable"
# Renewable electricity made on site and sold or fed into the grid (E1_13, step 64): production, not consumption.
EXPORTED_PRODUCTION = "own_generation_exported"
PRODUCTION_ONLY = (NON_RENEWABLE_PRODUCTION, EXPORTED_PRODUCTION)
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
    biogenic: Decimal | None = None  # kg biogenic CO2 per unit, from the same source row (step 58); None: not given


@dataclass(frozen=True)
class SpendIn:
    id: int
    entity_id: int
    scope3_category: int
    sector_code: str
    amount: Decimal
    currency: str
    country: str  # ISO alpha-3 of the supplier


@dataclass
class EmissionLine:
    answer_id: int | None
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
    scope3_category: int | None = None
    spend_line_id: int | None = None
    exchange_rate: Decimal | None = None
    amount_usd: Decimal | None = None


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
class BiogenicLine:
    """Direct biogenic CO2 of burning a fuel (E1 par. 31, ESRS26_E1-8_06). Reported apart from scope 1 and never added
    to any scope (step 58)."""
    answer_id: int
    entity_id: int
    site_id: int | None
    fuel: str
    quantity: Decimal
    unit: str
    factor_id: int | None = None
    factor_value: Decimal | None = None
    factor_unit: str = ""
    factor_source: str = ""
    kg_co2: Decimal | None = None
    status: str = "ok"
    data_quality: str = ""


@dataclass
class Result:
    emissions: list = field(default_factory=list)
    energy: list = field(default_factory=list)
    biogenic: list = field(default_factory=list)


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
    if factor is None and quantity == 0:  # 0 x any factor = 0: an explicit 0 needs no factor (step 58)
        line.kg_co2e = q(Decimal("0"))
        return line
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
    if factor is None and answer.value == 0:  # an explicit 0 is 0 MWh, whatever the energy content (step 58)
        mwh, status = q(Decimal("0")), "ok"
    elif carrier == "other_fossil_fuel" and answer.unit == "GJ":  # entered as energy: GJ / 3.6 = MWh
        mwh, status = q(answer.value / GJ_PER_MWH), "ok"
    elif factor is not None and factor.mj_per_unit is not None and factor.unit == answer.unit:
        mwh = q(answer.value * factor.mj_per_unit / MJ_PER_MWH)
        status = "ok"
    return EnergyLine(answer.id, answer.entity_id, answer.site_id, carrier, answer.value, answer.unit, mwh, Decimal("0"), status)


def _biogenic(answer, fuel, factor):
    """quantity x biogenic factor of the same source row. No factor, or a row without a biogenic value: factor missing."""
    line = BiogenicLine(answer.id, answer.entity_id, answer.site_id, fuel, answer.value, answer.unit,
                        data_quality=DATA_QUALITY[answer.label])
    if factor is None and answer.value == 0:  # an explicit 0 has no biogenic CO2 either (step 58)
        line.kg_co2 = q(Decimal("0"))
        return line
    if factor is None or factor.biogenic is None:
        line.status = "factor_missing"
        return line
    if factor.unit != answer.unit:
        line.status = "unit_mismatch"
        return line
    line.factor_id = factor.id
    line.factor_value = factor.biogenic
    line.factor_unit = f"kg CO2/{factor.unit}"
    line.factor_source = factor.source
    line.kg_co2 = q(answer.value * factor.biogenic)
    return line


def calculate(answers, factors) -> Result:
    factors = Factors(factors)
    result = Result()
    usable = [a for a in answers if a.label in DATA_QUALITY and a.value is not None]
    by_site = {}
    for a in usable:
        by_site.setdefault((a.key, a.site_id), []).append(a)

    for a in usable:
        if a.key == "E1_3":
            f = factors.find(STATIONARY_FUELS["natural_gas"], a.country)
            result.emissions.append(_line(a, 1, "stationary_combustion", "direct", a.value, a.unit, f))
            result.energy.append(_fuel_energy(a, "natural_gas", f))
            result.biogenic.append(_biogenic(a, "natural_gas", f))
        elif a.key == "E1_4":
            f = factors.find(STATIONARY_FUELS.get(a.kind), a.country)
            result.emissions.append(_line(a, 1, "stationary_combustion", "direct", a.value, a.unit, f))
            result.energy.append(_fuel_energy(a, a.kind, f))
            result.biogenic.append(_biogenic(a, a.kind, f))
        elif a.key == "E1_7" and a.kind in MOBILE_FUELS:
            f = factors.find(MOBILE_FUELS[a.kind], a.country)
            result.emissions.append(_line(a, 1, "mobile_combustion", "direct", a.value, a.unit, f))
            result.energy.append(_fuel_energy(a, a.kind, f))
            result.biogenic.append(_biogenic(a, a.kind, f))
        elif a.key == "E1_7" and a.kind == "ev_electricity":
            loc = factors.find("electricity.location", a.country)
            result.emissions.append(_line(a, 2, "purchased_electricity", "location_based", a.value, a.unit, loc))
            result.emissions.append(_line(a, 2, "purchased_electricity", "market_based", a.value, a.unit, _residual(factors, a.country)))
            result.energy.append(EnergyLine(a.id, a.entity_id, a.site_id, "electricity", a.value, a.unit, q(a.value / KWH_PER_MWH)))
        elif a.key == "E1_8":
            f = factors.find(REFRIGERANTS.get(a.kind), a.country)
            result.emissions.append(_line(a, 1, "fugitive", "direct", a.value, a.unit, f))
        elif a.key == "E1_5":
            f = factors.find("heat.district", a.country)
            result.emissions.append(_line(a, 2, "purchased_heat", "location_based", a.value, a.unit, f))
            result.emissions.append(_line(a, 2, "purchased_heat", "market_based", a.value, a.unit, f))
            result.energy.append(EnergyLine(a.id, a.entity_id, a.site_id, "heat", a.value, a.unit, q(a.value / GJ_PER_MWH)))
        elif a.key == "E1_10":  # cooling bought (step 57): no cooling factor in the factor files, so no value (TODO)
            f = factors.find("cooling.district", a.country)
            result.emissions.append(_line(a, 2, "purchased_cooling", "location_based", a.value, a.unit, f))
            result.emissions.append(_line(a, 2, "purchased_cooling", "market_based", a.value, a.unit, f))
            result.energy.append(EnergyLine(a.id, a.entity_id, a.site_id, "cooling", a.value, a.unit, q(a.value / GJ_PER_MWH)))
        elif a.key == "E1_6":
            _own_generation(a, by_site, result)
        elif a.key == "E1_13":  # handled with E1_6 of the same site; alone it cannot be checked (step 64)
            if not by_site.get(("E1_6", a.site_id)) and a.value > 0:
                result.energy.append(EnergyLine(a.id, a.entity_id, a.site_id, EXPORTED_PRODUCTION, a.value, a.unit,
                                                q(a.value / KWH_PER_MWH), status="exported_exceeds"))
        elif a.key == "E1_11":  # non-renewable production (E1-7_10, step 57): production only, its fuel is already counted
            mwh = q(a.value / KWH_PER_MWH)
            result.energy.append(EnergyLine(a.id, a.entity_id, a.site_id, NON_RENEWABLE_PRODUCTION, a.value, a.unit, mwh))
        elif a.key == "E1_1":
            _electricity(a, by_site, factors, result)
    return result


def _own_generation(a, by_site, result):
    """Renewable electricity made on site (E1_6) split into own use and the part sold or fed into the grid (E1_13,
    step 64). Own use is consumption (E1-7) and production; the exported part is production only. The split is
    exact: own use = E1_6 - E1_13. When E1_13 is more than E1_6, both lines get a status and count nowhere, so the
    tool never changes a value to make it fit."""
    exported_answers = by_site.get(("E1_13", a.site_id), [])
    exported = sum((e.value for e in exported_answers if e.value is not None), Decimal("0"))
    if exported > a.value:
        result.energy.append(EnergyLine(a.id, a.entity_id, a.site_id, "own_generation", a.value, a.unit,
                                        q(a.value / KWH_PER_MWH), q(a.value / KWH_PER_MWH), status="exported_exceeds"))
        for e in exported_answers:
            result.energy.append(EnergyLine(e.id, e.entity_id, e.site_id, EXPORTED_PRODUCTION, e.value, e.unit,
                                            q(e.value / KWH_PER_MWH), status="exported_exceeds"))
        return
    own = a.value - exported
    mwh = q(own / KWH_PER_MWH)
    result.energy.append(EnergyLine(a.id, a.entity_id, a.site_id, "own_generation", own, a.unit, mwh, mwh))
    for e in exported_answers:
        if e.value:
            result.energy.append(EnergyLine(e.id, e.entity_id, e.site_id, EXPORTED_PRODUCTION, e.value, e.unit,
                                            q(e.value / KWH_PER_MWH)))


def _residual(factors, country):
    code = "electricity.untracked" if country in NO_RESIDUAL_MIX else "electricity.residual_mix"
    return factors.find(code, country)


def _electricity(a, by_site, factors, result):
    """Purchased electricity of one site: location-based on all kWh; market-based split into kWh with guarantees
    of origin (factor 0) and the rest (supplier factor from E1_9, else residual mix). One line per part, no double counting."""
    loc = factors.find("electricity.location", a.country)
    result.emissions.append(_line(a, 2, "purchased_electricity", "location_based", a.value, a.unit, loc))
    goo_answers = by_site.get(("E1_2", a.site_id), [])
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
    supplier = by_site.get(("E1_9", a.site_id), [])
    if supplier:
        s = supplier[0]
        line = EmissionLine(a.id, a.entity_id, a.site_id, 2, "purchased_electricity", "market_based", rest, a.unit,
                            factor_value=s.value, factor_unit="kg CO2e/kWh", factor_source="supplier_factor",
                            factor_basis=f"answer:{s.id}", kg_co2e=q(rest * s.value), data_quality=DATA_QUALITY[a.label])
        result.emissions.append(line)
        return
    result.emissions.append(_line(a, 2, "purchased_electricity", "market_based", rest, a.unit, _residual(factors, a.country)))


def calculate_category3(answers, factors) -> list:
    """Scope 3 category 3 (fuel- and energy-related activities): quantity x well-to-tank factor, one line per answer."""
    factors = factors if isinstance(factors, Factors) else Factors(factors)
    out = []
    for a in answers:
        if a.label not in DATA_QUALITY or a.value is None:
            continue
        key = (a.key, a.kind if a.key in ("E1_4", "E1_7") else "")
        if key not in WELL_TO_TANK:
            continue
        line = _line(a, 3, "fuel_energy_related", "average_data", a.value, a.unit, factors.find(WELL_TO_TANK[key], a.country))
        line.scope3_category = 3
        out.append(line)
    return out


def calculate_spend(spend_lines, factors, rates) -> list:
    """Spend-based scope 3: amount / exchange rate (local currency per USD) = USD; USD x factor (kg CO2e per USD) = kg.

    The factor must be for the supplier country itself; there is no fallback to a region (owner decision)."""
    factors = factors if isinstance(factors, Factors) else Factors(factors)
    out = []
    for s in spend_lines:
        line = EmissionLine(
            answer_id=None, entity_id=s.entity_id, site_id=None, scope=3, category="spend", method="spend_based",
            quantity=s.amount, unit=s.currency, data_quality=SPEND_DATA_QUALITY, scope3_category=s.scope3_category,
            spend_line_id=s.id,
        )
        out.append(line)
        rate = rates.get(s.currency)
        factor = factors._by.get((f"eeio.{s.sector_code}", s.country))
        if rate is None:
            line.status = "rate_missing"
            continue
        line.exchange_rate = rate
        line.amount_usd = q(s.amount / rate)
        if factor is None:
            line.status = "factor_missing"
            continue
        if factor.unit != "USD":
            line.status = "unit_mismatch"
            continue
        line.factor_id = factor.id
        line.factor_value = factor.value
        line.factor_unit = "kg CO2e/USD"
        line.factor_source = factor.source
        line.factor_basis = factor.basis
        line.kg_co2e = q(s.amount * factor.value / rate)
    return out


def totals(lines):
    """Sum of kg CO2e per (scope, method) for lines with status ok."""
    out = {}
    for line in lines:
        if line.status == "ok" and line.kg_co2e is not None:
            key = (line.scope, line.method)
            out[key] = out.get(key, Decimal("0")) + line.kg_co2e
    return out
