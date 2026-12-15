"""The fact layer (SPEC 5.7): every stored value of a period as one row with the same columns: 8 fixed dimensions,
UD1-UD8, the amount and where it comes from. A read model: it changes no data and stores nothing. Exports and
overviews read facts from here, so each new topic is mapped once.

Amounts are exact decimals; nothing is calculated here except unit changes that are exact (kg to tonnes)."""

from dataclasses import dataclass, field
from decimal import Decimal

from access.policy import Action, require
from calculations import engine, energy_mix
from calculations.models import CalculationRun
from esrs import catalogue

from . import dimensions as dim
from . import mapping

KG_PER_TONNE = Decimal("1000")
LOCAL_CURRENCY = "local_currency"  # unit of an amount in the entity's own currency (S1_20, S1_23)
TEXT_LIMIT = 2000  # long narrative texts are cut in the export; the full text stays in the tool


@dataclass
class Fact:
    entity: str
    parent: str
    period: str
    datapoint: str
    unit: str
    origin: str
    line: str  # fixed unique number of the source row, e.g. ANS-12 (answer 12)
    amount: Decimal | None = None
    text: str = ""
    site: str = dim.NONE
    scenario: str = dim.SCENARIO_ACTUAL
    ud: dict = field(default_factory=dict)  # "ud1".."ud8" -> member key
    method: str = ""
    factor: str = ""
    entered_by: str = ""
    entered_at: object = None

    @property
    def reference(self):
        return reference(self.datapoint)

    def value(self, column):
        if column in dim.USER_DEFINED:
            return self.ud.get(column, dim.NONE)
        if column == "reference":
            return self.reference
        return getattr(self, column)


def reference(datapoint_id):
    """Where the regulation asks the datapoint, e.g. 'ESRS E1 §26(c)', from the official catalogue."""
    d = catalogue.load().datapoint(datapoint_id)
    number, *letters = d["paragraph"].split()
    standard = "ESRS 2" if d["topic"] == "ESRS2" else f"ESRS {d['topic']}"
    return f"{standard} §{number}" + "".join(f"({x})" for x in letters)


def _origin(label_or_quality):
    if label_or_quality in ("measured", "calculated", "estimated"):
        return label_or_quality
    if label_or_quality.startswith("estimated"):
        return "estimated"
    return "calculated"


def _parent(entity, group):
    return entity.unit.name if entity.unit_id else group.name


def _run(group, period):
    """The approved run of the period, else the latest run."""
    from review.services import approved_run_id

    run_id = approved_run_id(period)
    runs = CalculationRun.objects.filter(group=group, period=period)
    return runs.filter(pk=run_id).first() if run_id else runs.first()


def _answer_facts(period, entities, group):
    from datarequests.kinds import KEY_MATERIALS, POLLUTANTS, material_id, pollutant_id
    from datarequests.models import Answer, AnswerLabel
    from disclosures.services import key_materials, pollutants

    materials_by_id = {m.id: m for m in key_materials(period)}
    pollutants_by_id = {p.id: p for p in pollutants(period)}
    rows = (Answer.objects.filter(requested_question__request__period=period, entity__in=entities)
            .exclude(label=AnswerLabel.NOT_APPLICABLE).exclude(value__isnull=True)
            .select_related("entity__unit", "site", "entered_by", "requested_question__question", "requested_question__request").order_by("id"))
    from datarequests.conditions import condition_met, kind_allowed

    allowed = {}  # (requested question id, kind) -> asked; switched-off questions and kinds give no fact (step 27b)
    for a in rows:
        key = a.requested_question.question.key
        flag = (a.requested_question_id, a.kind)
        if flag not in allowed:
            request = a.requested_question.request
            allowed[flag] = condition_met(a.requested_question.question, request) and kind_allowed(a.kind, request)
        if not allowed[flag]:
            continue
        datapoint = mapping.question_datapoint(key, a.kind)
        material = None
        if key == KEY_MATERIALS:  # weight per key material (step 24b): UD6 is the key material
            material = materials_by_id.get(material_id(a.kind.split(".")[0]))
        pollutant = None
        if key == POLLUTANTS:  # amount per material pollutant (step 30a): the medium gives the datapoint, UD2 the pollutant
            pollutant = pollutants_by_id.get(pollutant_id(a.kind))
            datapoint = mapping.POLLUTANT_MEDIUM_DATAPOINT[pollutant.medium] if pollutant else None
        if datapoint is None:
            continue
        carrier = mapping.KIND_CARRIER.get(a.kind) or mapping.QUESTION_CARRIER.get(key)
        ud = {"ud5": "consolidated_group"}
        if carrier:
            ud["ud1"] = carrier
        for column, part in zip(mapping.QUESTION_KIND_DIMENSIONS.get(key, ()), a.kind.split(".") if a.kind else ()):
            ud[column] = part
        if material is not None:
            ud["ud6"] = material.name
        if pollutant is not None:
            ud["ud2"] = pollutant.name
        unit = a.entity.local_currency if a.unit == LOCAL_CURRENCY else a.unit
        yield Fact(entity=a.entity.name, parent=_parent(a.entity, group), period=period.name, datapoint=datapoint,
                   unit=unit, origin=_origin(a.label), line=f"ANS-{a.id}", amount=a.value, text=_with_explanation(a.text, a.reason),
                   site=a.site.name if a.site_id else dim.NONE, ud=ud, method=f"{key}{':' + a.kind if a.kind else ''}",
                   entered_by=a.entered_by.full_name, entered_at=a.entered_at)


def _with_explanation(text, explanation):
    """Step 53 (SPEC 5.3): the explanation of the entity goes to the Text column of the export, after any text answer."""
    explanation = (explanation or "").strip()
    if not explanation:
        return text
    return f"{text} | {explanation}"[:TEXT_LIMIT] if text else explanation[:TEXT_LIMIT]


def _spend_facts(period, entities, group):
    from scope3.models import SpendLine

    for s in (SpendLine.objects.filter(period=period, entity__in=entities)
              .select_related("entity__unit", "spend_category", "entered_by").order_by("id")):
        yield Fact(entity=s.entity.name, parent=_parent(s.entity, group), period=period.name, datapoint=mapping.SPEND_DATAPOINT,
                   unit=s.currency, origin=_origin(s.label), line=f"SPL-{s.id}", amount=s.amount, text=_with_explanation(s.spend_category.name, s.reason),
                   ud={"ud4": f"scope3_cat{s.spend_category.scope3_number}", "ud5": "consolidated_group"},
                   entered_by=s.entered_by.full_name, entered_at=s.entered_at)


def _emission_facts(run, entities, group, period):
    for r in (run.emissions.filter(entity__in=entities, status="ok")
              .select_related("entity__unit", "site", "entered_by", "factor__library_version").order_by("id")):
        datapoint, category = mapping.EMISSION_DATAPOINT[(r.scope, r.method)]
        if r.scope == 3:
            category = f"scope3_cat{r.scope3_category}"
        factor = ""
        if r.factor_value is not None:
            version = f" ({r.factor.library_version.name} {r.factor.library_version.version})" if r.factor_id else ""
            factor = f"{r.factor_value.normalize():f} {r.factor_unit}{version}"
        yield Fact(entity=r.entity.name, parent=_parent(r.entity, group), period=period.name, datapoint=datapoint,
                   unit="tCO2e", origin=_origin(r.data_quality), line=f"EMR-{r.id}", amount=r.kg_co2e / KG_PER_TONNE,
                   site=r.site.name if r.site_id else dim.NONE, ud={"ud4": category, "ud5": "consolidated_group"},
                   method=r.method, factor=factor, entered_by=r.entered_by.full_name, entered_at=r.entered_at)


def _energy_facts(run, entities, group, period):
    for e in (run.energy.filter(entity__in=entities, status="ok").exclude(carrier__in=engine.PRODUCTION_ONLY)
              .select_related("entity__unit", "site").order_by("id")):  # production is not consumption (steps 57, 64)
        yield Fact(entity=e.entity.name, parent=_parent(e.entity, group), period=period.name, datapoint=mapping.ENERGY_DATAPOINT,
                   unit="MWh", origin="calculated", line=f"ENR-{e.id}", amount=e.mwh,
                   site=e.site.name if e.site_id else dim.NONE, ud={"ud1": e.carrier, "ud5": "consolidated_group"},
                   entered_at=run.started_at)


def _biogenic_facts(run, entities, group, period):
    """E1-8_06 per fuel line in tonnes (step 58). Its own datapoint, so it never adds to scope 1."""
    for b in (run.biogenic.filter(entity__in=entities, status="ok")
              .select_related("entity__unit", "site", "factor__library_version", "answer__entered_by").order_by("id")):
        version = f" ({b.factor.library_version.name} {b.factor.library_version.version})" if b.factor_id else ""
        yield Fact(entity=b.entity.name, parent=_parent(b.entity, group), period=period.name, datapoint=mapping.BIOGENIC_DATAPOINT,
                   unit="tCO2e", origin=_origin(b.data_quality), line=f"BIO-{b.id}", amount=b.kg_co2 / KG_PER_TONNE,
                   site=b.site.name if b.site_id else dim.NONE, ud={"ud1": b.fuel, "ud5": "consolidated_group"},
                   method="direct", factor=f"{b.factor_value.normalize():f} {b.factor_unit}{version}",
                   entered_by=b.answer.entered_by.full_name, entered_at=b.answer.entered_at)


def _mix_facts(run, entities, group, period):
    """The E1-7 split per entity. The total (E1-7_01) comes from the energy lines, so it is not repeated here."""
    for entity in entities:
        mix = energy_mix.calculate(energy_mix.lines_of_run(run, entity))
        for key, datapoint in energy_mix.DATAPOINTS.items():
            if key == "total":
                continue
            yield Fact(entity=entity.name, parent=_parent(entity, group), period=period.name, datapoint=datapoint,
                       unit="MWh", origin="calculated", line=f"MIX-{run.id}-{entity.id}-{key}", amount=mix.totals[key],
                       ud={"ud5": "consolidated_group"}, method="aib_residual_mix", entered_at=run.started_at)


def _water_facts(period, entities, group):
    """E3-4 consumption per site, calculated as withdrawal - discharge (step 23). Withdrawal, discharge, recycled and
    stored are answer facts already; consumption in water stress repeats the consumption of a marked site only."""
    from calculations import water
    from datarequests.services import request_for
    from disclosures.services import water_stress_site_ids

    request = request_for(period)
    if request is None:
        return
    for s in water.sites(request, entities, water_stress_site_ids(period)):
        if s.consumption is None or s.negative:
            continue
        entity = s.site.entity
        metrics = ["consumption"] + (["consumption_water_stress"] if s.water_stress else [])
        for m in metrics:
            yield Fact(entity=entity.name, parent=_parent(entity, group), period=period.name, datapoint=water.DATAPOINTS[m],
                       unit="m3", origin="calculated", line=f"WAT-{s.site.id}-{m}", amount=s.consumption, site=s.site.name,
                       method="withdrawal_minus_discharge", ud={"ud5": "consolidated_group"})


def _waste_facts(period, entities, group):
    """E5-5 shares per entity (step 24): diverted, disposal and unknown as a percentage of the entity's total waste,
    also per hazardousness (UD2) and per treatment (UD7). The total itself is the sum of the answer facts, so it is not
    repeated here."""
    from calculations import waste
    from datarequests.services import request_for

    request = request_for(period)
    if request is None:
        return
    for row in waste.entities(request, entities):
        t_ = waste.totals([row])
        entity = row.entity
        for g, ud, amount in waste_shares(t_):
            if amount is None:
                continue
            suffix = "-".join(ud.values()) or "all"
            yield Fact(entity=entity.name, parent=_parent(entity, group), period=period.name, datapoint=waste.DATAPOINTS[g],
                       unit="percent", origin="calculated", line=f"WST-{entity.id}-{g}-{suffix}", amount=amount,
                       method="share_of_total_waste", ud={**ud, "ud5": "consolidated_group"})


def waste_shares(t_):
    """The E5-5 shares of any selection of entities: (group, ud, percentage). Also used per node (step 48)."""
    from calculations import waste

    shares = []
    for g, treatments in waste.GROUPS.items():
        shares.append((g, {}, t_.share(g)))
        if g != "unknown":
            shares += [(g, {"ud2": h}, t_.share(g, h)) for h in waste.HAZARDS]
            shares += [(g, {"ud7": tr}, t_.treatment_share(tr)) for tr in treatments]
    return shares


def _material_facts(period, entities, group):
    """E5-4 total weight of all key materials per entity (13 b), calculated from the weights per key material."""
    from calculations import materials
    from datarequests.services import request_for
    from disclosures.services import key_materials

    request = request_for(period)
    if request is None:
        return
    listed = key_materials(period)
    rows = materials.values(request, entities)
    for entity in entities:
        total = materials.totals(listed, [r for r in rows if r[0] == entity.id]).total
        if total is None:
            continue
        yield Fact(entity=entity.name, parent=_parent(entity, group), period=period.name, datapoint=materials.DATAPOINTS["all_total"],
                   unit="t", origin="calculated", line=f"KMT-{entity.id}", amount=total, method="sum_of_key_materials",
                   ud={"ud5": "consolidated_group"})


def _key_material_facts(period, group):
    """E5-4 paragraph 13 (a): each key material of the group's list, with the raw materials it contains."""
    from calculations import materials
    from disclosures.services import key_materials

    for m in key_materials(period):
        text = f"{m.name}: {m.description}" + (f" ({m.raw_materials})" if m.raw_materials else "")
        yield Fact(entity=group.name, parent=dim.NONE, period=period.name, datapoint=materials.DATAPOINTS["description"],
                   unit=dim.NONE, origin="measured", line=f"KMD-{m.id}", text=text[:TEXT_LIMIT], ud={"ud6": m.name},
                   entered_by=m.updated_by.full_name, entered_at=m.updated_at)


def _key_product_facts(period, group):
    """E5 paragraph 15 per key product of the group's list (step 24c): durability and repairability as text, the
    designed recyclability rates of the product and its packaging calculated from the weights. UD6 is the product."""
    from calculations import materials
    from disclosures.services import key_products

    for p in key_products(period):
        rates = materials.recyclability(p)
        base = {"entity": group.name, "parent": dim.NONE, "period": period.name, "entered_by": p.updated_by.full_name,
                "entered_at": p.updated_at}
        for key in ("durability", "repairability"):
            yield Fact(datapoint=materials.PRODUCT_DATAPOINTS[key], unit=dim.NONE, origin="measured", line=f"KPR-{p.id}-{key}",
                       text=getattr(p, key)[:TEXT_LIMIT], ud={"ud6": p.name}, **base)
        for key in ("product_rate", "packaging_rate"):
            amount = getattr(rates, key)
            if amount is None:
                continue
            yield Fact(datapoint=materials.PRODUCT_DATAPOINTS[key], unit="percent", origin="calculated", line=f"KPR-{p.id}-{key}",
                       amount=amount, method="recyclable_weight_share", ud={"ud6": p.name}, **base)


def _biodiversity_facts(period, group):
    """E4-5 (step 31): each location of a material E4 IRO (paragraph 19 (a)), with the sensitive area and its type (b)
    and the activity (c); each metric of the group (paragraph 20) with its own unit."""
    from disclosures.services import biodiversity

    locations, metrics = biodiversity(period)
    base = {"entity": group.name, "parent": dim.NONE, "period": period.name, "origin": "measured"}
    for b in locations:
        who = {"entered_by": b.updated_by.full_name, "entered_at": b.updated_at, "site": b.site.name}
        yield Fact(datapoint="ESRS26_E4-5_01", unit=dim.NONE, line=f"BDL-{b.id}-iro",
                   text=f"{b.iro.item.sub_topic.code}: {b.iro.description}"[:TEXT_LIMIT], **base, **who)
        if b.sensitive_area:
            yield Fact(datapoint="ESRS26_E4-5_02", unit=dim.NONE, line=f"BDL-{b.id}-area",
                       text=f"{b.sensitive_area} ({b.area_type})"[:TEXT_LIMIT], **base, **who)
            yield Fact(datapoint="ESRS26_E4-5_03", unit=dim.NONE, line=f"BDL-{b.id}-activity", text=b.activity[:TEXT_LIMIT], **base, **who)
    for m in metrics:
        yield Fact(datapoint="ESRS26_E4-5_04", unit=m.unit, line=f"BDM-{m.id}", amount=m.value,
                   text=f"{m.name}: {m.method}"[:TEXT_LIMIT], method="group_metric", entered_by=m.updated_by.full_name,
                   entered_at=m.updated_at, **base)


def _workforce_facts(period, entities, group):
    """S1-5 and S1-7 per entity (step 27): employees in total and per gender (UD1), the rate of turnover and the coverage
    by collective bargaining and by workers' representatives. Each entity is one country (owner decision, 10 December
    2026), so the country follows from the entity. The counts per gender and contract are the answer facts themselves."""
    from calculations import workforce
    from datarequests.services import request_for

    from calculations import eea
    from disclosures.services import country_regions

    request = request_for(period)
    if request is None:
        return
    regions = country_regions(period)
    for row in workforce.entities(request, entities):
        t_ = workforce.totals([row])
        entity = row.entity
        values = [("employees", {}, "persons", t_.employees)]
        values += [("employees", {"ud1": g}, "persons", t_.headcount(g)) for g in workforce.GENDERS] if t_.employees is not None else []
        values += [(m, {}, "percent", getattr(t_, m)) for m in ("turnover", "bargaining")]
        # S1-7 by the EEA list (step 27f): coverage in an EEA country (24 b) or outside the EEA (24 c); workers'
        # representatives only for EEA countries (25 a). Each entity is one country.
        in_eea = eea.is_eea(entity.country)
        values.append(("bargaining_eea" if in_eea else "bargaining_outside_eea", {}, "percent", t_.bargaining))
        region = "" if in_eea else regions.get(entity.country, "")  # 24 (c): the region chosen by the group admin
        if in_eea:
            values.append(("representatives", {}, "percent", t_.representatives))
        for metric, ud, unit, amount in values:
            if amount is None:
                continue
            suffix = "-".join(ud.values()) or "all"
            yield Fact(entity=entity.name, parent=_parent(entity, group), period=period.name, datapoint=workforce.DATAPOINTS[metric],
                       unit=unit, origin="calculated", line=f"WFC-{entity.id}-{metric}-{suffix}", amount=amount,
                       text=region if metric == "bargaining_outside_eea" else "",
                       method=f"workforce_{metric}", ud={**ud, "ud5": "consolidated_group"})


def _conditions_facts(period, entities, group):
    """S1-9 and S1-11 to S1-16 per entity (step 27b): the shares, hours per employee, coverage, rates, gender pay gap and
    fines in EUR that the tool calculates. The counts themselves are the answer facts."""
    from calculations import working_conditions as wc
    from calculations import workforce
    from datarequests.services import request_for

    request = request_for(period)
    if request is None:
        return
    for row in wc.entities(request, entities, workforce.entities(request, entities), period):
        t_ = wc.totals([row])
        entity = row.entity
        for metric, ud, unit, amount in conditions_values(t_, row.workers):
            if amount is None:
                continue
            suffix = "-".join(ud.values()) or "all"
            yield Fact(entity=entity.name, parent=_parent(entity, group), period=period.name, datapoint=wc.DATAPOINTS[metric],
                       unit=unit, origin="calculated", line=f"WCO-{entity.id}-{metric}-{suffix}", amount=amount,
                       method=f"conditions_{metric}", ud={**ud, "ud5": "consolidated_group"})


def conditions_values(t_, workers):
    """The S1-9 and S1-11 to S1-16 values of any selection of entities: (metric, ud, unit, amount). Also per node."""
    values = [(m, {}, "percent", getattr(t_, m)()) for m in ("below_wage", "disability", "reviews", "hs_coverage",
                                                           "family_leave", "pay_gap")]
    values += [("training", {}, "hours", t_.training()), ("accident_rate", {}, "rate", t_.accident_rate()),
               ("fines", {}, "EUR", t_.fines())]
    values += [("accident_rate", {"ud2": w}, "rate", t_.accident_rate(w)) for w in workers]
    return values


def conduct_values(t_):
    """The G1-4 to G1-6 values of any selection of entities: (metric, ud, unit, amount). Also per node."""
    from calculations import business_conduct as bc

    values = [("fines", {}, "EUR", t_.fines()), ("contributions", {}, "EUR", t_.contributions()),
              ("within_terms", {}, "percent", t_.within_terms())]
    values += [("contributions", {"ud2": x}, "EUR", t_.contributions(x)) for x in bc.RECIPIENTS]
    return values


def _conduct_facts(period, entities, group):
    """G1-4, G1-5 and G1-6 per entity (step 28b): the fines and political contributions in EUR (in total and per type of
    recipient, UD2) and the percentage of invoices paid within standard terms. The counts themselves are the answer
    facts."""
    from calculations import business_conduct as bc
    from datarequests.services import request_for

    request = request_for(period)
    if request is None:
        return
    for row in bc.entities(request, entities, period):
        t_ = bc.totals([row])
        entity = row.entity
        for metric, ud, unit, amount in conduct_values(t_):
            if amount is None:
                continue
            suffix = "-".join(ud.values()) or "all"
            yield Fact(entity=entity.name, parent=_parent(entity, group), period=period.name, datapoint=bc.DATAPOINTS[metric],
                       unit=unit, origin="calculated", line=f"GCO-{entity.id}-{metric}-{suffix}", amount=amount,
                       method=f"conduct_{metric}", ud={**ud, "ud5": "consolidated_group"})


def _group_s1_facts(period, group):
    """The group's calculated S1 figures (step 27b): top management per gender in % (S1-8_02) and the remuneration
    ratio (S1-15_02). The two amounts of the ratio are not exported: only the group and the auditor see them."""
    from calculations import working_conditions as wc

    counts, highest, median = wc.group_inputs(period)
    shares = wc.top_management(counts)
    values = [("top_management", {"ud1": g}, "percent", shares[g]) for g in shares]
    values.append(("remuneration_ratio", {}, "ratio", wc.remuneration_ratio(highest, median)))
    for metric, ud, unit, amount in values:
        if amount is None:
            continue
        suffix = "-".join(ud.values()) or "all"
        yield Fact(entity=group.name, parent=dim.NONE, period=period.name, datapoint=wc.DATAPOINTS[metric], unit=unit,
                   origin="calculated", line=f"GS1-{metric}-{suffix}", amount=amount, method=f"conditions_{metric}", ud=ud)
    # S1-7 paragraph 24 (b) (step 27f): does the group have a collective bargaining agreement in the EEA? yes / no.
    from calculations import workforce
    from datarequests.services import request_for

    request = request_for(period)
    if request is not None:
        any_eea = workforce.totals(workforce.entities(request, list(group.entities.all()))).bargaining_in_eea
        if any_eea is not None:
            yield Fact(entity=group.name, parent=dim.NONE, period=period.name, datapoint=workforce.DATAPOINTS["bargaining_eea_any"],
                       unit=dim.NONE, origin="calculated", line="GS1-bargaining_eea_any", text="yes" if any_eea else "no",
                       method="workforce_bargaining_eea_any")


# Group answers that are not a fact themselves (step 27b): the two amounts of the remuneration ratio (S1-15_02).
PRIVATE_GROUP_DATAPOINTS = {"ESRS26_S1-15_02"}
COUNT_DATAPOINTS = {"ESRS26_S1-8_01": "ud1"}  # group counts per gender: unit persons, the part is the gender


def _supplier_category_facts(period, group):
    """G1 paragraph 18 (a) per supplier category of the group's list (step 28a): the standard payment terms in days
    (G1-6_02) and, only when different, the terms for SME suppliers (G1-6_03). UD8 is the category."""
    from disclosures.services import supplier_categories

    for c in supplier_categories(period):
        for key, datapoint in mapping.SUPPLIER_CATEGORY_DATAPOINTS.items():
            days = getattr(c, key)
            if days is None:
                continue
            yield Fact(entity=group.name, parent=dim.NONE, period=period.name, datapoint=datapoint, unit="days",
                       origin="measured", line=f"SUP-{c.id}-{key}", amount=Decimal(days), ud={"ud8": c.name},
                       entered_by=c.updated_by.full_name, entered_at=c.updated_at)


def _group_facts(period, group):
    from disclosures.models import NarrativeAnswer
    from esrs.models import DatapointAnswer

    for a in DatapointAnswer.objects.filter(period=period, not_applicable=False).select_related("updated_by").order_by("id"):
        _, unit, _ = catalogue.ask_of(catalogue.load().datapoint(a.datapoint_id))
        yield Fact(entity=group.name, parent=dim.NONE, period=period.name, datapoint=a.datapoint_id, unit=unit or dim.NONE,
                   origin="measured", line=f"GRA-{a.id}", amount=a.value, text=a.text[:TEXT_LIMIT],
                   ud={"ud3": a.part} if a.part else {}, entered_by=a.updated_by.full_name, entered_at=a.updated_at)
    for n in (NarrativeAnswer.objects.filter(section__period=period, not_applicable=False)
              .select_related("updated_by").order_by("id")):
        if n.datapoint_id in PRIVATE_GROUP_DATAPOINTS:
            continue
        amount = n.amount if n.amount is not None else (Decimal(n.year) if n.year else None)
        unit = "EUR" if n.amount is not None else ("year" if n.year else dim.NONE)
        ud, text = {}, n.text[:TEXT_LIMIT]
        if n.datapoint_id in COUNT_DATAPOINTS:
            unit, ud = "persons", {COUNT_DATAPOINTS[n.datapoint_id]: n.part}
        elif n.part and n.datapoint_id.startswith("ESRS26_S1-10_"):
            text = f"{n.part}: {text}"  # one yes/no per country of the entities (S1-10, step 27b)
        yield Fact(entity=group.name, parent=dim.NONE, period=period.name, datapoint=n.datapoint_id, unit=unit,
                   origin="measured", line=f"NAR-{n.id}", amount=amount, text=text, ud=ud,
                   entered_by=n.updated_by.full_name if n.updated_by_id else "", entered_at=n.updated_at)


def facts(actor, group, period, entity=None) -> list[Fact]:
    """All facts of the period. With an entity: only that entity's facts (entity users never see other entities or the
    group answers). Rights are checked on the server."""
    if entity is not None:
        require(actor, Action.VIEW_ENTITY_DATA, entity, period)
        entities = [entity]
    else:
        require(actor, Action.VIEW_GROUP, group)
        entities = list(group.entities.select_related("unit").order_by("name"))
    out = list(_answer_facts(period, entities, group)) + list(_spend_facts(period, entities, group))
    out += list(_water_facts(period, entities, group))
    out += list(_waste_facts(period, entities, group))
    out += list(_workforce_facts(period, entities, group))
    out += list(_conditions_facts(period, entities, group))
    out += list(_material_facts(period, entities, group))
    out += list(_conduct_facts(period, entities, group))
    run = _run(group, period)
    if run is not None:
        out += list(_emission_facts(run, entities, group, period)) + list(_energy_facts(run, entities, group, period))
        out += list(_biogenic_facts(run, entities, group, period))
        out += list(_mix_facts(run, entities, group, period))
    if entity is None:
        out += list(_group_facts(period, group))
        out += list(_key_material_facts(period, group))
        out += list(_key_product_facts(period, group))
        out += list(_supplier_category_facts(period, group))
        out += list(_biodiversity_facts(period, group))
        out += list(_group_s1_facts(period, group))
    return out
