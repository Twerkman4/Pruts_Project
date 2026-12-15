"""Which ESRS datapoint each stored value belongs to (SPEC 5.7). Every datapoint ID here must exist in the official
catalogue in reference/ (test). Input lines point to the datapoint they feed; calculated lines carry the datapoint they
answer."""

from disclosures.pollutants import hazard_classes

# Data request questions (entity input). The profile questions (P1 sites, P2 NACE code) give no fact.
QUESTION_DATAPOINT = {
    "E1_1": "ESRS26_E1-7_01",  # electricity bought -> total energy consumption
    "E1_2": "ESRS26_E1-8_04",  # guarantees of origin -> market-based scope 2
    "E1_3": "ESRS26_E1-7_07",  # natural gas
    "E1_4": "ESRS26_E1-7_01",  # other fuels at the site (see QUESTION_KIND_DATAPOINT)
    "E1_5": "ESRS26_E1-7_01",  # heat or steam bought
    "E1_6": "ESRS26_E1-7_11",  # electricity made on site -> renewable energy production
    "E1_7": "ESRS26_E1-7_06",  # fuel for vehicles (see QUESTION_KIND_DATAPOINT)
    "E1_8": "ESRS26_E1-8_01",  # refrigerant added -> scope 1
    "E1_9": "ESRS26_E1-8_04",  # supplier emission factor -> market-based scope 2
    "E1_10": "ESRS26_E1-7_01",  # cooling bought (step 57)
    "E1_11": "ESRS26_E1-7_10",  # electricity made on site from non-renewable sources -> non-renewable production
    "E1_12": "ESRS26_E1-8_04",  # country of the guarantees of origin -> market-based scope 2 (text)
    "E3_1": "ESRS26_E3-4_03",  # water withdrawn (step 23)
    "E3_2": "ESRS26_E3-4_04",  # water discharged
    "E3_3": "ESRS26_E3-4_05",  # water recycled and reused
    "E3_4": "ESRS26_E3-4_06",  # water stored
    "E2_1": "ESRS26_E2-4_01",  # amount per material pollutant; the medium gives E2-4_01, _02 or _03 (POLLUTANT_MEDIUM_DATAPOINT)
    "E2_2": "ESRS26_E2-4_04",  # primary microplastics (see QUESTION_KIND_DATAPOINT)
    # Substances (step 30b): the kind gives the datapoint (QUESTION_KIND_DATAPOINT); UD2 is the main SVHC hazard class.
    "E2_3": "ESRS26_E2-5_01",
    "E2_4": "ESRS26_E2-5_05",
    "E2_5": "ESRS26_E2-5_09",
    "E5_1": "ESRS26_E5-5_06",  # waste per hazardousness and treatment -> total waste (step 24)
    "E5_2": "ESRS26_E5-5_10",  # radioactive waste
    "E5_3": "ESRS26_E5-4_03",  # weight per key material; the secondary part goes to E5-4_04 (MATERIAL_PART_DATAPOINT)
    # Own workforce (step 27): counts per entity. S1_1 goes to S1-5_03 or S1-5_04 by contract (QUESTION_KIND_DATAPOINT).
    "S1_2": "ESRS26_S1-5_05",  # non-guaranteed hours employees
    "S1_3": "ESRS26_S1-5_06",  # permanent employees at the start -> rate of turnover
    "S1_4": "ESRS26_S1-5_06",  # permanent employees who left -> rate of turnover
    "S1_5": "ESRS26_S1-6_01",  # non-employees
    "S1_6": "ESRS26_S1-7_01",  # employees covered by collective bargaining -> coverage
    "S1_7": "ESRS26_S1-7_05",  # employees at sites with workers' representatives -> coverage
    # Own workforce part 2 (step 27b): counts, hours and amounts per entity; the tool calculates the percentages.
    "S1_8": "ESRS26_S1-9_03",  # employees below the adequate wage benchmark -> share
    "S1_9": "ESRS26_S1-11_01",  # employees with disabilities -> share
    "S1_10": "ESRS26_S1-12_01",  # employees with a performance and career development review -> share
    "S1_11": "ESRS26_S1-12_02",  # training hours -> hours per employee
    "S1_12": "ESRS26_S1-13_01",  # people covered by the health and safety management system -> coverage
    "S1_13": "ESRS26_S1-13_02",  # fatalities from work-related accidents
    "S1_14": "ESRS26_S1-13_03",  # fatalities from work-related ill health
    "S1_15": "ESRS26_S1-13_04",  # recordable work-related accidents
    "S1_16": "ESRS26_S1-13_05",  # hours worked -> rate of recordable work-related accidents
    "S1_17": "ESRS26_S1-13_06",  # cases of recordable work-related ill health
    "S1_18": "ESRS26_S1-13_07",  # days lost
    "S1_19": "ESRS26_S1-14_01",  # employees entitled to family-related leave -> share
    "S1_20": "ESRS26_S1-15_01",  # gross pay and paid hours per gender -> gender pay gap
    "S1_21": "ESRS26_S1-16_01",  # incidents of discrimination
    "S1_22": "ESRS26_S1-16_02",  # human rights incidents
    "S1_23": "ESRS26_S1-16_03",  # fines, penalties and compensation (local currency)
    # Business conduct (step 28b): counts and amounts per entity; the tool calculates EUR totals and the percentage.
    "G1_1": "ESRS26_G1-4_01",  # convictions and sanctions
    "G1_2": "ESRS26_G1-4_02",  # fines (local currency)
    "G1_3": "ESRS26_G1-5_01",  # political contributions per type of recipient (local currency)
    "G1_4": "ESRS26_G1-6_04",  # invoices paid, all and within standard terms -> percentage
    "G1_5": "ESRS26_G1-6_05",  # outstanding legal proceedings for late payment
}
# Questions with combined kinds: the user-defined dimension of each part of the kind, in order (SPEC 5.7).
QUESTION_KIND_DIMENSIONS = {"E5_1": ("ud2", "ud7"), "S1_1": ("ud1", "ud2"), "S1_12": ("ud2",), "S1_13": ("ud2",),
                            "S1_15": ("ud2",), "S1_16": ("ud2",), "S1_20": ("ud1",),
                            "G1_3": ("ud2",), "E2_4": ("ud2",), "E2_5": ("ud2",)}  # type of recipient of a political contribution (step 28b)  # worker type; gender (step 27b)  # hazardousness, waste treatment; gender, contract
# Amount per material pollutant (E2_1, step 30a): the medium of the pollutant gives the datapoint; UD2 is the pollutant.
POLLUTANT_MEDIUM_DATAPOINT = {"air": "ESRS26_E2-4_01", "water": "ESRS26_E2-4_02", "soil": "ESRS26_E2-4_03"}
# Weight per key material (E5_3, step 24b): the second part of the kind gives the datapoint; UD6 is the key material.
MATERIAL_PART_DATAPOINT = {"total": "ESRS26_E5-4_03", "secondary": "ESRS26_E5-4_04"}
# Substances of ESRS E2-5 (step 30b): the action of each kind gives the datapoint.
SOC_DATAPOINT = {"procured": "ESRS26_E2-5_01", "manufactured": "ESRS26_E2-5_02", "placed_on_market": "ESRS26_E2-5_03",
                 "released": "ESRS26_E2-5_04"}
SVHC_DATAPOINT = {"procured": "ESRS26_E2-5_05", "manufactured": "ESRS26_E2-5_06", "placed_on_market": "ESRS26_E2-5_07",
                  "released": "ESRS26_E2-5_08"}
SVHC_USED_DATAPOINT = {"used": "ESRS26_E2-5_09", "released": "ESRS26_E2-5_10"}
HAZARD_CLASSES = hazard_classes().ids  # svhc01 to svhc09, from the owner's file (draft)
QUESTION_KIND_DATAPOINT = {
    **{("E2_3", f"soc_{a}"): d for a, d in SOC_DATAPOINT.items()},
    **{("E2_4", f"{h}.{a}"): d for h in HAZARD_CLASSES for a, d in SVHC_DATAPOINT.items()},
    **{("E2_5", f"{h}.{a}"): d for h in HAZARD_CLASSES for a, d in SVHC_USED_DATAPOINT.items()},
    ("E2_2", "microplastics_used"): "ESRS26_E2-4_04", ("E2_2", "microplastics_released"): "ESRS26_E2-4_05",
    ("E1_4", "heating_oil"): "ESRS26_E1-7_06", ("E1_4", "lpg"): "ESRS26_E1-7_06", ("E1_4", "diesel"): "ESRS26_E1-7_06",
    ("E1_4", "coal"): "ESRS26_E1-7_05", ("E1_4", "other_fossil_fuel"): "ESRS26_E1-7_08",
    ("E1_7", "ev_electricity"): "ESRS26_E1-7_01",
    # Employees by gender and contract (S1_1, step 27): permanent -> S1-5_03, temporary -> S1-5_04.
    **{("S1_1", f"{g}.{c}"): d for g in ("male", "female", "other", "not_reported")
       for c, d in (("permanent", "ESRS26_S1-5_03"), ("temporary", "ESRS26_S1-5_04"))},
}
# Energy carrier (UD1) of each question; kinds of E1_4 and E1_7 are carriers themselves.
QUESTION_CARRIER = {"E1_1": "electricity", "E1_2": "electricity", "E1_3": "natural_gas", "E1_5": "heat", "E1_6": "own_generation",
                    "E1_9": "electricity", "E1_10": "cooling", "E1_11": "own_generation_non_renewable", "E1_12": "electricity"}
KIND_CARRIER = {"heating_oil": "heating_oil", "lpg": "lpg", "diesel": "diesel", "petrol": "petrol",
                "other_fuel": "other_fuel", "ev_electricity": "electricity", "coal": "coal", "other_fossil_fuel": "other_fossil_fuel"}

# Scope 3 amounts (entity input) feed the scope 3 total.
SPEND_DATAPOINT = "ESRS26_E1-8_05"

# Calculated emissions: (scope, method) -> (datapoint, GHG category UD4).
EMISSION_DATAPOINT = {
    (1, "direct"): ("ESRS26_E1-8_01", "scope1"),
    (2, "location_based"): ("ESRS26_E1-8_03", "scope2_location"),
    (2, "market_based"): ("ESRS26_E1-8_04", "scope2_market"),
    (3, "average_data"): ("ESRS26_E1-8_05", "scope3"),
    (3, "spend_based"): ("ESRS26_E1-8_05", "scope3"),
}
ENERGY_DATAPOINT = "ESRS26_E1-7_01"
BIOGENIC_DATAPOINT = "ESRS26_E1-8_06"  # E1 par. 31, apart from scope 1 (step 58)


# Questions with a value that give no input fact of their own (step 64). E1_13 is the part of E1_6 fed into the grid:
# E1_6 already gives renewable production (E1-7_11), and the energy mix uses E1_13 for own use (E1_6 - E1_13). An own
# fact would count the same kWh twice.
NO_OWN_FACT = {"E1_13"}


def question_datapoint(key, kind=""):
    if key == "E5_3" and kind:
        return MATERIAL_PART_DATAPOINT[kind.split(".")[-1]]
    return QUESTION_KIND_DATAPOINT.get((key, kind)) or QUESTION_DATAPOINT.get(key)


# The group's list of supplier categories (G1 paragraph 18 (a), step 28a): days per category, UD8 = the category.
SUPPLIER_CATEGORY_DATAPOINTS = {"standard_days": "ESRS26_G1-6_02", "sme_days": "ESRS26_G1-6_03"}


def all_datapoints():
    from calculations import business_conduct, materials, waste, water, workforce, working_conditions
    from calculations.energy_mix import DATAPOINTS

    ids = set(POLLUTANT_MEDIUM_DATAPOINT.values()) | set(QUESTION_DATAPOINT.values()) | set(QUESTION_KIND_DATAPOINT.values()) | {SPEND_DATAPOINT, ENERGY_DATAPOINT}
    return ids | {d for d, _ in EMISSION_DATAPOINT.values()} | set(DATAPOINTS.values()) | set(water.DATAPOINTS.values()) | set(waste.DATAPOINTS.values()) | set(materials.DATAPOINTS.values()) | set(materials.PRODUCT_DATAPOINTS.values()) | set(workforce.DATAPOINTS.values()) | set(working_conditions.DATAPOINTS.values()) | set(SUPPLIER_CATEGORY_DATAPOINTS.values()) | set(business_conduct.DATAPOINTS.values())
