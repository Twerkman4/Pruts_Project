"""How the tool asks for each datapoint. This is a choice of the tool, not ESRS text.

The ESRS text, names, data types and phase-ins come from the reference file (reference.py).
"""

from dataclasses import dataclass, field, replace

TEXT, AMOUNT, YEAR, YES_NO, CLASSIFICATION = "text", "amount", "year", "yes_no", "classification"
COUNT = "count"  # a whole number of people, stored in the amount (S1-8, step 27b)
PERCENT = "percent"  # 0 to 100, exact decimal, stored in the amount (GOV-1, GOV-2; step 43)

PLAN, CAPEX, SCENARIO = "has_transition_plan", "has_fossil_capex", "uses_scenario_analysis"
HIGH_IMPACT = "high_climate_impact"  # E1 par. 27 (step 58): switches the coal and other fossil fuel kinds of E1_4 on
SWITCHES = [PLAN, CAPEX, SCENARIO, HIGH_IMPACT]


@dataclass(frozen=True)
class Ask:
    datapoint_id: str
    kind: str = TEXT
    parts: tuple = ()
    when: tuple = ()  # pairs of (switch, value) that must all hold
    optional: bool = False
    sub_topics: tuple = ()  # only asked when one of these sub-topics is material (S1, step 27b); empty: always
    per_country: bool = False  # one part per country of the group's entities (S1-10, step 27b)
    amount_parts: tuple = ()  # parts asked as an amount in EUR in a text ask (E4-3 offsets financing, step 31)
    unless_material: str = ""  # only asked when this topic is not material (IRO-2_03 for E1, step 43)
    when_phase_in: bool = False  # only asked when the group left out a datapoint by a phase-in in the period (BP-2, step 60)
    if_any_material: tuple = ()  # only asked when one of these topics is material (GDR-P_05 and _06 for S1 to S4, step 60)


@dataclass(frozen=True)
class NarrativeRequirement:
    code: str
    asks: tuple = field(default_factory=tuple)
    switches: tuple = ()


NARRATIVE = {
    "E1-1": NarrativeRequirement(
        code="E1-1",
        switches=(PLAN, CAPEX),
        asks=(
            Ask("ESRS26_E1-1_01", when=((PLAN, True),)),
            Ask("ESRS26_E1-1_02", kind=AMOUNT, parts=("coal", "oil", "gas"), when=((PLAN, True), (CAPEX, True))),
            Ask("ESRS26_E1-1_03", when=((PLAN, True),)),
            Ask("ESRS26_E1-1_04", when=((PLAN, True),)),
            Ask("ESRS26_E1-1_05", when=((PLAN, True),)),
            Ask("ESRS26_E1-1_06", when=((PLAN, False),)),
            Ask("ESRS26_E1-1_07", kind=YEAR, when=((PLAN, False),), optional=True),
        ),
    ),
    "E1-2": NarrativeRequirement(
        code="E1-2",
        switches=(SCENARIO,),
        asks=(
            Ask("ESRS26_E1-2_01", kind=CLASSIFICATION),
            Ask("ESRS26_E1-2_02"),
            Ask("ESRS26_E1-2_03"),
            Ask("ESRS26_E1-2_04", when=((SCENARIO, True),)),
            Ask("ESRS26_E1-2_05", kind=YES_NO, when=((SCENARIO, True),)),
            Ask("ESRS26_E1-2_06", kind=YES_NO, when=((SCENARIO, True),)),
            Ask("ESRS26_E1-2_07", when=((SCENARIO, True),)),
            Ask("ESRS26_E1-2_08", when=((SCENARIO, True),)),
            Ask("ESRS26_E1-2_09", when=((SCENARIO, True),)),
            Ask("ESRS26_E1-2_10", kind=YEAR, when=((SCENARIO, True),)),
        ),
    ),
    "E1-7": NarrativeRequirement(code="E1-7", switches=(HIGH_IMPACT,)),  # only the start question; the numbers are calculated
    "E1-3": NarrativeRequirement(
        code="E1-3",
        asks=(
            Ask("ESRS26_E1-3_01"),
            Ask("ESRS26_E1-3_02"),
            Ask("ESRS26_E1-3_03", parts=("short", "medium", "long")),
        ),
    ),
}

# The switch that the capex question depends on.
SWITCH_NEEDS = {CAPEX: (PLAN, True)}

# Which datapoint each field of a policy, action or target answers.
POLICY_FIELDS = {
    "key_contents": "ESRS26_GDR-P_01",
    "scope": "ESRS26_GDR-P_02",
    "third_party_standards": "ESRS26_GDR-P_03",
    "stakeholder_interests": "ESRS26_GDR-P_04",  # social topics only (S1 to S4), step 60
}
ACTION_FIELDS = {
    "description": "ESRS26_GDR-A_01",
    "timeframe": "ESRS26_GDR-A_02",
    "scope": "ESRS26_GDR-A_03",
    "expected_outcomes": "ESRS26_GDR-A_04",
    "resources_type": "ESRS26_GDR-A_05",
    "preconditions": "ESRS26_GDR-A_06",
    "resources_amount_eur": "ESRS26_GDR-A_07",
    "resources_line_item": "ESRS26_GDR-A_07",
    "future_resources_min_eur": "ESRS26_GDR-A_08",
    "future_resources_max_eur": "ESRS26_GDR-A_08",
    "decarbonisation_lever": "ESRS26_E1-5_01",
    "achieved_reduction_tco2e": "ESRS26_E1-5_02",
    "expected_reduction_tco2e": "ESRS26_E1-5_03",
    "related_to_water_stress": "ESRS26_E3-2_01",
}
TARGET_FIELDS = {
    "relation_to_policies": "ESRS26_GDR-T_01",
    "metric_kind": "ESRS26_GDR-T_03",
    "unit": "ESRS26_GDR-T_03",
    "scope_description": "ESRS26_GDR-T_04",
    "milestones_description": "ESRS26_GDR-T_06",
    "methodology": "ESRS26_GDR-T_07",
    "required_by_law": "ESRS26_GDR-T_08",
    "scenarios": "ESRS26_GDR-T_09",
    "science_based": "ESRS26_GDR-T_10",
    "share_scope1": "ESRS26_E1-6_01",
    "share_scope2": "ESRS26_E1-6_03",
    "share_scope3": "ESRS26_E1-6_04",
    "coverage_scope1": "ESRS26_E1-6_11",
    "coverage_scope2": "ESRS26_E1-6_12",
    "coverage_scope3": "ESRS26_E1-6_14",
    "gases_covered": "ESRS26_E1-6_15",
    "statement_1_5": "ESRS26_E1-6_16",
    "framework_and_pathway": "ESRS26_E1-6_17",
    "future_developments": "ESRS26_E1-6_18",
}
VALUE_DATAPOINTS = ("ESRS26_GDR-T_02", "ESRS26_GDR-T_05")
NO_POLICIES = NO_ACTIONS = "ESRS26_GDR_01"
NO_TARGETS = "ESRS26_GDR-T_11"


def all_referenced_ids():
    ids = {a.datapoint_id for n in TOPIC_NARRATIVE.values() for r in n.values() for a in r.asks} | {WATER_STRESS_ACTIONS}
    ids |= set(POLICY_FIELDS.values()) | set(ACTION_FIELDS.values()) | set(TARGET_FIELDS.values())
    ids |= set(VALUE_DATAPOINTS) | {NO_POLICIES, NO_TARGETS}
    ids |= set(SWITCH_DATAPOINTS.values())
    ids |= set(G1_SUPPLIER_CATEGORY_DATAPOINTS)  # the list of supplier categories in the G1 section (step 28a)
    ids |= set(E4_LIST_DATAPOINTS)  # the locations and metrics in the E4 section (step 31)
    ids |= set(ESRS2_DERIVED)  # shown on the ESRS 2 page, derived by the tool (step 43)
    return ids


def material_sub_topics(section) -> set:
    """Codes of the material sub-topics of the section's topic; kept on the section object for one request."""
    codes = getattr(section, "_material_sub_topics", None)
    if codes is None:
        from .services import topic_status

        codes = {st.code for st in topic_status(section.period, section.topic_code).sub_topics}
        section._material_sub_topics = codes
    return codes


def _sub_topics_hold(needed, section):
    return not needed or bool(set(needed) & material_sub_topics(section))


def part_kind(ask, part):
    """The kind of one part of an ask: AMOUNT for the amount parts of a text ask, else the kind of the ask."""
    return AMOUNT if part in ask.amount_parts else ask.kind


def _not_material(topic, section):
    from .services import topic_status

    return not topic_status(section.period, topic).material


def _phase_in_used(section) -> bool:
    from esrs.services import omitted_ids

    return bool(omitted_ids(section.period))


def applies(ask, section):
    if ask.unless_material and not _not_material(ask.unless_material, section):
        return False
    if ask.when_phase_in and not _phase_in_used(section):
        return False
    if ask.if_any_material and all(_not_material(topic, section) for topic in ask.if_any_material):
        return False
    return all(getattr(section, switch) is value for switch, value in ask.when) and _sub_topics_hold(ask.sub_topics, section)


def switch_applies(switch, section):
    need = SWITCH_NEEDS.get(switch)
    if need is not None and getattr(section, need[0]) is not need[1]:
        return False
    return _sub_topics_hold(SWITCH_SUB_TOPICS.get(switch, ()), section)


def parts_of(ask, section):
    """The parts of an ask: fixed, or the countries of the group's active entities (per_country). ("",) for none."""
    if ask.per_country:
        from tenancy.models import Entity

        countries = Entity.objects.filter(group_id=section.period.group_id, is_active=True).values_list("country", flat=True)
        return tuple(sorted(set(countries))) or ("",)
    return ask.parts or ("",)


# Per topic (step 22): the narrative requirements and start questions of each topic. Policies, actions and targets
# (GDR-P, GDR-A, GDR-T) are the same screens for every topic. E2 to E5 get their own asks in their own steps.
TOPICS = ("E1", "E2", "E3", "E4", "E5", "S1", "S2", "S3", "S4", "G1")
# E3 (step 23): paragraph 11, only a yes/no; paragraph 13 is a mark per action (Action.related_to_water_stress).
E3_NARRATIVE = {"E3-1": NarrativeRequirement(code="E3-1", asks=(Ask("ESRS26_E3-1_01", kind=YES_NO),))}
WATER_STRESS_ACTIONS = "ESRS26_E3-2_01"
# E5 (step 24): paragraph 9 (circular principles in key products) and paragraph 16 (a) (the waste streams). The key
# materials and key products (paragraphs 13 and 15) follow once their list is decided.
CIRCULAR_PRINCIPLES = "applies_circular_principles"  # start question of E5-1 (owner, 11 December 2026)
E5_NARRATIVE = {
    "E5-1": NarrativeRequirement(code="E5-1", switches=(CIRCULAR_PRINCIPLES,),
                                 asks=(Ask("ESRS26_E5-1_01", when=((CIRCULAR_PRINCIPLES, True),)),)),
    "E5-5": NarrativeRequirement(code="E5-5", asks=(Ask("ESRS26_E5-5_05"),)),
}
# E2 (step 30b): the three start questions of E2-5 (paragraphs 18 to 20, sub-topic E2.4). The first two switch the
# entity questions E2_3 and E2_4 (manufacturer, formulator or importer) and E2_5 (user of substances) on
# (datarequests.conditions). The third asks the names of the SVHCs in articles (E2-5_11 and E2-5_12).
MAKES_SUBSTANCES = "makes_substances"
USES_SUBSTANCES = "uses_substances"
SVHC_IN_ARTICLES = "svhc_in_articles"
E2_SWITCHES = [MAKES_SUBSTANCES, USES_SUBSTANCES, SVHC_IN_ARTICLES]
E2_NARRATIVE = {
    "E2-5": NarrativeRequirement(code="E2-5", switches=tuple(E2_SWITCHES), asks=(
        Ask("ESRS26_E2-5_11", when=((SVHC_IN_ARTICLES, True),), sub_topics=("E2.4",)),
        Ask("ESRS26_E2-5_12", when=((SVHC_IN_ARTICLES, True),), sub_topics=("E2.4",)),
    )),
}
# E4 (step 31): almost only text of the group; no grid for entities. E4-1 is asked after "yes" to the start question
# on a transition plan for biodiversity (paragraph 11). E4-3 and E4-4 are asked after "yes" to the use of biodiversity
# offsets (paragraphs 15 and 17); the financing effects of the offsets are an amount in EUR. The locations (E4-5
# paragraph 19) and the group's own metrics (paragraph 20) are lists in the E4 section (E4_LIST_DATAPOINTS).
BIODIVERSITY_PLAN = "has_biodiversity_plan"
BIODIVERSITY_OFFSETS = "uses_biodiversity_offsets"
OFFSET_PARTS = ("aim", "financing", "area", "offset_type", "standard")
E4_NARRATIVE = {
    "E4-1": NarrativeRequirement(code="E4-1", switches=(BIODIVERSITY_PLAN,), asks=(
        Ask("ESRS26_E4-1_01", when=((BIODIVERSITY_PLAN, True),)),
    )),
    "E4-2": NarrativeRequirement(code="E4-2", asks=(Ask("ESRS26_E4-2_01"), Ask("ESRS26_E4-2_02"))),
    "E4-3": NarrativeRequirement(code="E4-3", switches=(BIODIVERSITY_OFFSETS,), asks=(
        Ask("ESRS26_E4-3_01", parts=OFFSET_PARTS, amount_parts=("financing",), when=((BIODIVERSITY_OFFSETS, True),)),
    )),
    "E4-4": NarrativeRequirement(code="E4-4", asks=(Ask("ESRS26_E4-4_01", when=((BIODIVERSITY_OFFSETS, True),)),)),
}
E4_LIST_DATAPOINTS = ("ESRS26_E4-5_01", "ESRS26_E4-5_02", "ESRS26_E4-5_03", "ESRS26_E4-5_04")
# S1 (step 27): the group's texts of S1-1 to S1-3, the explanation of S1-5 paragraph 20 (e) and the European Works
# Council of S1-7 paragraph 25 (b). Datapoints that apply only "if" something is the case (S1-2_02, S1-2_03, S1-5_07) are
# optional. The counts of S1-5 to S1-7 come from the entities (questions S1_1 to S1_7).
NON_EMPLOYEES = "non_employees_material"  # S1 AR 12: switches question S1_5 (S1-6) on for the entities
ADEQUATE_WAGE = "all_paid_adequate_wage"  # S1-9 / AR 18: "no" switches question S1_8 on for the entities
TOP_MANAGEMENT_GENDERS = ("male", "female", "other", "not_reported")
S1_NARRATIVE = {
    "S1-1": NarrativeRequirement(code="S1-1", asks=(
        Ask("ESRS26_S1-1_01"),
        Ask("ESRS26_S1-1_02", kind=YES_NO, parts=("trafficking", "forced_labour", "child_labour")),
    )),
    "S1-2": NarrativeRequirement(code="S1-2", asks=(
        Ask("ESRS26_S1-2_01"),
        Ask("ESRS26_S1-2_02", optional=True),
        Ask("ESRS26_S1-2_03", optional=True),
        Ask("ESRS26_S1-2_04"),
        Ask("ESRS26_S1-2_05", kind=YES_NO),
        Ask("ESRS26_S1-2_06"),
    )),
    "S1-3": NarrativeRequirement(code="S1-3", asks=(Ask("ESRS26_S1-3_01"), Ask("ESRS26_S1-3_02"))),
    "S1-5": NarrativeRequirement(code="S1-5", switches=(NON_EMPLOYEES,), asks=(Ask("ESRS26_S1-5_07", optional=True),)),
    "S1-7": NarrativeRequirement(code="S1-7", asks=(Ask("ESRS26_S1-7_06", kind=YES_NO),)),
    # Step 27b. S1-8: top management headcount per gender (AR 17); the percentages are calculated. S1-9: the start
    # question answers S1-9_01; the share of employees below the benchmark comes from the entities (S1_8). S1-10: one
    # yes/no per country of the entities ("yes" = employees there are not covered). S1-15_02: two amounts, the ratio is
    # calculated (AR 35). The sub-topics follow the plan (owner decision 11, 10 December 2026).
    "S1-8": NarrativeRequirement(code="S1-8", asks=(
        Ask("ESRS26_S1-8_01", kind=COUNT, parts=TOP_MANAGEMENT_GENDERS, sub_topics=("S1.5",)),
    )),
    "S1-9": NarrativeRequirement(code="S1-9", switches=(ADEQUATE_WAGE,), asks=(
        Ask("ESRS26_S1-9_02", sub_topics=("S1.1",)),
    )),
    "S1-10": NarrativeRequirement(code="S1-10", asks=tuple(
        Ask(f"ESRS26_S1-10_0{n}", kind=YES_NO, per_country=True, sub_topics=("S1.1",)) for n in range(1, 5)
    )),
    "S1-15": NarrativeRequirement(code="S1-15", asks=(
        Ask("ESRS26_S1-15_02", kind=AMOUNT, parts=("highest", "median"), sub_topics=("S1.1",)),
    )),
}


def from_catalogue(topic, kinds=None, parts=None, sub_topics=None, exclude=(), drs=None):
    """The narrative requirements of a topic that only the group fills in (S2 to S4, plan "Plan S1 tot en met S4"):
    every datapoint of the topic in the official catalogue, except the policies, actions and targets (GDR), as a text
    ask. `kinds` and `parts` change the kind or the parts of a datapoint. A datapoint that the catalogue marks as
    conditional is optional: the group answers it when it applies (owner decision, 10 December 2026). `sub_topics`
    asks a datapoint only when one of its sub-topics is material; `exclude` leaves out datapoints that the tool asks
    elsewhere (G1, step 28a: the entity grid and the list of supplier categories). `drs` keeps only these disclosure
    requirements (ESRS 2, step 43)."""
    from esrs.catalogue import load

    kinds, parts, sub_topics = kinds or {}, parts or {}, sub_topics or {}
    out = {}
    for d in load().datapoints:
        if d["topic"] != topic or ".GDR-" in d["id"] or d["id"] in exclude or (drs is not None and d["dr"] not in drs):
            continue
        ask = Ask(d["id"], kind=kinds.get(d["id"], TEXT), parts=parts.get(d["id"], ()), optional=bool(d.get("conditional")),
                  sub_topics=tuple(sub_topics.get(d["id"], ())))
        requirement = out.setdefault(d["dr"], NarrativeRequirement(code=d["dr"]))
        out[d["dr"]] = NarrativeRequirement(code=d["dr"], asks=requirement.asks + (ask,))
    return out


# S2 (step 27c): workers in the value chain. Only the group fills it in; no grid for entities. Three yes/no datapoints:
# the policy covers trafficking, forced labour and child labour (S2-1_02), a supplier code of conduct (S2-1_03), a
# grievance mechanism (S2-2_05).
S2_NARRATIVE = from_catalogue("S2", kinds={"ESRS26_S2-1_02": YES_NO, "ESRS26_S2-1_03": YES_NO, "ESRS26_S2-2_05": YES_NO},
                              parts={"ESRS26_S2-1_02": ("trafficking", "forced_labour", "child_labour")})
# S3 (step 27d): affected communities; S3-2_06 grievance mechanism is yes/no.
S3_NARRATIVE = from_catalogue("S3", kinds={"ESRS26_S3-2_06": YES_NO})
# S4 (step 27e): consumers and end-users; S4-2_04 grievance mechanism is yes/no.
S4_NARRATIVE = from_catalogue("S4", kinds={"ESRS26_S4-2_04": YES_NO})
# G1 (step 28a): business conduct. The group answers the texts and three yes/no datapoints; each ask counts only when
# its sub-topic is material (G1.1 corporate culture and anti-corruption, G1.2 political influence, G1.3 relationships
# with suppliers). The metrics of G1-4, G1-5_01, G1-6_04 and G1-6_05 come from the entities (step 28b); the days of the
# standard payment terms (G1-6_02, G1-6_03) come from the group's list of supplier categories.
G1_ENTITY_DATAPOINTS = ("ESRS26_G1-4_01", "ESRS26_G1-4_02", "ESRS26_G1-5_01", "ESRS26_G1-6_04", "ESRS26_G1-6_05")
G1_SUPPLIER_CATEGORY_DATAPOINTS = ("ESRS26_G1-6_02", "ESRS26_G1-6_03")
G1_SUB_TOPICS = {
    **{f"ESRS26_G1-1_0{n}": ("G1.1",) for n in (1, 2, 3)},
    **{f"ESRS26_G1-2_0{n}": ("G1.3",) for n in (1, 2, 3, 4)},
    **{f"ESRS26_G1-2_0{n}": ("G1.1",) for n in (5, 6, 7)},
    "ESRS26_G1-5_02": ("G1.2",), "ESRS26_G1-5_03": ("G1.2",),
    "ESRS26_G1-6_01": ("G1.3",),
}
G1_NARRATIVE = from_catalogue("G1", kinds={"ESRS26_G1-1_01": YES_NO, "ESRS26_G1-1_02": YES_NO, "ESRS26_G1-2_03": YES_NO},
                              sub_topics=G1_SUB_TOPICS, exclude=G1_ENTITY_DATAPOINTS + G1_SUPPLIER_CATEGORY_DATAPOINTS)
# ESRS 2 basis (step 43, SPEC 5.12): BP-1, GOV-1 to GOV-4, IRO-1 and IRO-2. Always applies, no policies, actions or
# targets. The tool derives datapoints from what it already holds (esrs2.derived); the group answers the rest.
# Step 60: BP-2 (paragraphs 8 to 10, the use of phase-ins) is asked only when the group left out a datapoint by a
# phase-in in the period; BP-2_02 and BP-2_09 are derived from the left-out datapoints. GDR-P_05 and GDR-P_06
# (paragraph 43, an overarching human rights policy) are asked when a social topic (S1 to S4) is material.
GENERAL = "ESRS2"
ESRS2_DRS = ("BP-1", "BP-2", "GOV-1", "GOV-2", "GOV-3", "GOV-4", "IRO-1", "IRO-2")
ESRS2_DERIVED = ("ESRS26_BP-1_01", "ESRS26_BP-1_04", "ESRS26_BP-1_05", "ESRS26_BP-2_02", "ESRS26_BP-2_09",
                 "ESRS26_IRO-1_06", "ESRS26_IRO-2_01", "ESRS26_IRO-2_02", "ESRS26_IRO-2_05")
ESRS2_PERCENT = ("ESRS26_GOV-1_01", "ESRS26_GOV-1_03", "ESRS26_GOV-2_04")
SOCIAL_TOPICS = ("S1", "S2", "S3", "S4")
# Step 62: ESRS 2 paragraph 14 (GOV-2_01 to GOV-2_04) applies when sustainability performance is part of the incentive
# schemes. A start question decides it; with "yes" the four datapoints are required (not applicable with a reason is
# allowed), with "no" they are not asked. An open start question blocks approval.
INCENTIVES = "has_sustainability_incentives"
INCENTIVE_DATAPOINTS = ("ESRS26_GOV-2_01", "ESRS26_GOV-2_02", "ESRS26_GOV-2_03", "ESRS26_GOV-2_04")


def _esrs2_ask(ask):
    if ask.datapoint_id in INCENTIVE_DATAPOINTS:
        return replace(ask, when=((INCENTIVES, True),), optional=False)
    if ask.datapoint_id == "ESRS26_IRO-2_03":
        return replace(ask, unless_material="E1", optional=False)
    if ask.datapoint_id.startswith("ESRS26_BP-2_"):
        return replace(ask, when_phase_in=True)
    return ask


ESRS2_NARRATIVE = {
    code: NarrativeRequirement(code=code, asks=tuple(_esrs2_ask(a) for a in requirement.asks),
                               switches=(INCENTIVES,) if code == "GOV-2" else ())
    for code, requirement in from_catalogue(GENERAL, kinds={i: PERCENT for i in ESRS2_PERCENT}, drs=ESRS2_DRS,
                                            exclude=ESRS2_DERIVED).items()
}
ESRS2_NARRATIVE["GDR-P"] = NarrativeRequirement(code="GDR-P", asks=(
    Ask("ESRS26_GDR-P_05", kind=YES_NO, if_any_material=SOCIAL_TOPICS),
    Ask("ESRS26_GDR-P_06", optional=True, if_any_material=SOCIAL_TOPICS),
))
TOPIC_NARRATIVE = {"E1": NARRATIVE, "ESRS2": ESRS2_NARRATIVE, "E2": E2_NARRATIVE, "E3": E3_NARRATIVE, "E4": E4_NARRATIVE, "E5": E5_NARRATIVE, "S1": S1_NARRATIVE, "S2": S2_NARRATIVE,
                   "S3": S3_NARRATIVE, "S4": S4_NARRATIVE, "G1": G1_NARRATIVE}
SECTION_TOPICS = (GENERAL,) + TOPICS  # every topic with a group disclosures section
TOPIC_SWITCHES = {"ESRS2": [INCENTIVES], "E1": SWITCHES, "E2": E2_SWITCHES, "E4": [BIODIVERSITY_PLAN, BIODIVERSITY_OFFSETS], "E5": [CIRCULAR_PRINCIPLES], "S1": [NON_EMPLOYEES, ADEQUATE_WAGE]}
# Start questions that are themselves the answer to a datapoint (step 27b)
SWITCH_DATAPOINTS = {ADEQUATE_WAGE: "ESRS26_S1-9_01"}
# Start questions that are only asked when one of these sub-topics is material (step 27b)
SWITCH_SUB_TOPICS = {ADEQUATE_WAGE: ("S1.1",), **{s: ("E2.4",) for s in E2_SWITCHES}}
ALL_SWITCHES = [s for switches in TOPIC_SWITCHES.values() for s in switches]


def narrative_for(topic):
    return TOPIC_NARRATIVE.get(topic, {})


def switches_for(topic):
    return TOPIC_SWITCHES.get(topic, [])

GDR = {"policies": "GDR-P", "actions": "GDR-A", "targets": "GDR-T"}
GDR_PARAGRAPHS = {"policies": ["ESRS2.42", "ESRS2.39"], "actions": ["ESRS2.45", "ESRS2.46", "ESRS2.39"], "targets": ["ESRS2.51", "ESRS2.52"]}
E1_EXTRA_PARAGRAPHS = {"policies": [], "actions": ["E1.22"], "targets": ["E1.24"]}  # E1 paragraphs 22 and 24


class _ByTopic(dict):
    def __init__(self, build):
        super().__init__()
        self._build = build

    def __missing__(self, topic):
        if topic not in TOPICS:
            raise KeyError(topic)
        self[topic] = self._build(topic)
        return self[topic]


def _gdr_datapoint(topic, kind):
    """The datapoint 'ESRS26_<topic>.GDR-P' (or -A, -T) of the official catalogue: its DR and paragraph."""
    from esrs.catalogue import load

    return load().datapoint(f"ESRS26_{topic}.{GDR[kind]}")


# The disclosure requirement of policies, actions and targets per topic (E1-4, E2-1, E4-2, ...), from the catalogue.
ITEM_REQUIREMENTS = _ByTopic(lambda topic: {kind: _gdr_datapoint(topic, kind)["dr"] for kind in GDR})
# The official paragraphs shown on the policies, actions and targets pages of a topic.
ITEM_PARAGRAPHS = _ByTopic(lambda topic: {
    kind: [_gdr_datapoint(topic, kind)["paragraph_key"], *(E1_EXTRA_PARAGRAPHS[kind] if topic == "E1" else []), *GDR_PARAGRAPHS[kind]]
    for kind in GDR
})
