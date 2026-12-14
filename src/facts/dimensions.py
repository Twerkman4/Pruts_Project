"""The fixed layout of a fact row (SPEC 5.7): 8 fixed dimensions, 8 user-defined dimensions (UD1-UD8) and the value
columns. The layout and the members are set in the tool (owner decision, 10 December 2026); nobody edits them on screen.
Column names and their header descriptions are in the language file: facts.col.<key> and facts.col.<key>.help."""

from disclosures.pollutants import hazard_classes

FIXED = ["entity", "parent", "period", "scenario", "datapoint", "site", "unit", "origin"]
USER_DEFINED = ["ud1", "ud2", "ud3", "ud4", "ud5", "ud6", "ud7", "ud8"]
VALUES = ["amount", "text", "reference", "line", "method", "factor", "entered_by", "entered_at"]
COLUMNS = FIXED + USER_DEFINED + VALUES

NONE = "None"  # an empty dimension
SCENARIO_ACTUAL = "Actual"

# The members of each user-defined dimension. A fact may only use these values (test).
MEMBERS = {
    # Gender (S1) or energy carrier (E1): never both on one fact.
    "ud1": {"male", "female", "other", "not_reported", "electricity", "own_generation", "natural_gas", "heat", "lpg",
            "diesel", "petrol", "heating_oil", "other_fuel", "cooling", "own_generation_non_renewable", "coal",
            "other_fossil_fuel"},
    # Worker type (S1) or pollutant / hazard class (E2, E5): never both on one fact. Members come with the S1/E2 steps;
    # waste hazardousness (E5-5) since step 24.
    "ud2": {"hazardous", "non_hazardous", "permanent", "temporary",  # contract type (S1-5) since step 27
            "employee", "non_employee", "other_worker",  # worker type (S1-13) since step 27b
            "political_party", "elected_representative", "intermediary",  # type of recipient (G1-5) since step 28b
            *hazard_classes().ids},  # main SVHC hazard class (E2-5) since step 30b, from the owner's file
    "ud3": {"short", "medium", "long"},  # time horizon
    "ud4": {"scope1", "scope2_location", "scope2_market"} | {f"scope3_cat{n}" for n in range(1, 16)},  # GHG category
    "ud5": {"consolidated_group", "other"},  # consolidation scope (E1-8)
    # Material (E5): the key materials that the group admin lists (owner decision, 11 December 2026). The members are
    # that list, so they are not fixed here (OPEN_MEMBERS).
    "ud6": set(),
    # Waste treatment (E5-5 paragraph 16 (c) to (e), step 24).
    "ud7": {"preparation_for_reuse", "recycling", "other_recovery", "incineration", "landfill", "other_disposal", "unknown"},
    # Supplier category (G1-6): the categories that the group admin lists (owner decision, 11 December 2026, step 28a).
    "ud8": set(),
}
# Dimensions whose members (also) come from a list of the group. UD2 since step 30a: the material pollutants that the
# group admin lists (E2-4); its fixed members above stay the only values for the other topics.
OPEN_MEMBERS = {"ud2", "ud6", "ud8"}
ORIGINS = {"measured", "calculated", "estimated"}
