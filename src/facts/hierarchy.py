"""Account and dimension trees like OneStream (step 47, SPEC 5.1). A read model on the fact layer: it stores nothing.

The account dimension is the datapoints of the official catalogue, grouped per topic under their disclosure
requirements. A parent account is the sum of its children where the ESRS builds it up (ACCOUNT_CHILDREN); a parent
with summable facts of its own shows those (for example E1-7_01, which also holds energy that is not split yet).

Each user-defined dimension has a tree with totals (UD_TREES). Members without a total (pollutants, supplier
categories) are listed as they are. Only summable facts add up (facts.xlsx.summable); a share, rate or average is
shown only where it has one value. Exact decimals.

Step 48 adds the consolidation logic per account (facts.account_catalogue): only the UDs and the branch an account
allows; a Top member per UD; the values Local, Translated (EUR at the Cornerstone rate), Share (100%), Elimination (0)
and Consolidated; ratios calculated again at the node (facts.consolidation); the inputs of a ratio per kind; and the
Flow of a stock account (FLOWS)."""

import re
from dataclasses import dataclass, field
from decimal import Decimal

from core.texts import MissingText, t
from esrs import catalogue

from . import account_catalogue as ac
from . import dimensions as dim
from .consolidation import key as ratio_key
from .xlsx import summable, theme_of

E17 = "ESRS26_E1-7_"
GHG_TOTALS = {  # tool accounts (no datapoint of their own): scope 1 + scope 2 + scope 3
    "ghg_total_location": ("ESRS26_E1-8_01", "ESRS26_E1-8_03", "ESRS26_E1-8_05"),
    "ghg_total_market": ("ESRS26_E1-8_01", "ESRS26_E1-8_04", "ESRS26_E1-8_05"),
}
ENERGY_PRODUCTION = "energy_production"
ACCOUNT_CHILDREN = {
    f"{E17}01": (f"{E17}02", f"{E17}03", f"{E17}04"),
    f"{E17}02": tuple(f"{E17}{n:02d}" for n in range(5, 10)),
    ENERGY_PRODUCTION: (f"{E17}10", f"{E17}11"),
    "ESRS26_S1-5_01": ("ESRS26_S1-5_03", "ESRS26_S1-5_04"),
    **GHG_TOTALS,
}
TOOL_ACCOUNTS = {"ghg_total_location": "E1-8", "ghg_total_market": "E1-8", ENERGY_PRODUCTION: "E1-7"}  # -> DR
TOOL_UNITS = {"ghg_total_location": "tCO2e", "ghg_total_market": "tCO2e"}  # a total adds up only this unit

CURRENCY = re.compile(r"^[A-Z]{3}$")  # ISO 4217 codes; the other units are not all capitals (MWh, m3, tCO2e)
SHARE = Decimal("1")  # 100%: every entity is under financial control (SPEC 5.1)
ELIMINATION = Decimal("0")  # intercompany stays out of the input (SPEC 6.3)
# Flow dimension of a stock account (SPEC 5.1): opening + other movements - leavers = closing. Member -> question.
FLOWS = {"ESRS26_S1-5_03": {"opening": "S1_3", "leavers": "S1_4"}}

# UD trees: dimension -> [(total key, children)]; a child may itself be a (key, children) group.
UD_TREES = {
    "ud1": [("total_gender", ["male", "female", "other", "not_reported"]),
            ("total_energy_carrier", ["electricity", "own_generation", "natural_gas", "heat", "lpg", "diesel", "petrol",
                                      "heating_oil", "other_fuel", "cooling", "own_generation_non_renewable", "coal",
                                      "other_fossil_fuel"])],
    "ud2": [("total_contract", ["permanent", "temporary"]),
            ("total_worker_type", ["employee", "non_employee", "other_worker"]),
            ("total_hazardousness", ["hazardous", "non_hazardous"]),
            ("total_recipient", ["political_party", "elected_representative", "intermediary"]),
            ("total_hazard_class", "hazard_classes")],
    "ud3": [("total_time_horizon", ["short", "medium", "long"])],
    "ud4": [("total_scope3", [f"scope3_cat{n}" for n in range(1, 16)])],
    "ud5": [("total_consolidation_scope", ["consolidated_group", "other"])],
    "ud6": [("total_key_materials", "open")],
    "ud7": [("total_treatment", [("diverted", ["preparation_for_reuse", "recycling", "other_recovery"]),
                                 ("directed", ["incineration", "landfill", "other_disposal"]), "unknown"])],
}


def member_label(member):
    for key in (f"kind.{member}", f"dim.member.{member}"):
        try:
            return t(key)
        except MissingText:
            continue
    return member  # a name from a list of the group (key material, pollutant, supplier category)


@dataclass
class Value:
    """The consolidation values of one cell (SPEC 5.1). Share is 100% and Elimination 0, so Consolidated = Translated."""
    local: Decimal | None = None
    local_unit: str = ""  # empty when the entities under the node use more than one unit (currency)
    translated: Decimal | None = None
    consolidated: Decimal | None = None
    ratio: bool = False  # not added up; calculated again at the node
    consolidates: bool = True  # False: the account is not consolidated (only Local)

    @property
    def share(self):
        return None if self.ratio or not self.consolidates or self.translated is None else self.translated * SHARE

    @property
    def elimination(self):
        return None if self.ratio or not self.consolidates or self.translated is None else ELIMINATION


def _add(values):
    values = [v for v in values if v is not None]
    if not values:
        return None
    units = {v.local_unit for v in values}
    locals_ = [v.local for v in values]
    translated = [v.translated for v in values]
    return Value(local=sum(locals_, Decimal(0)) if len(units) == 1 and None not in locals_ and "" not in units else None,
                 local_unit=units.pop() if len(units) == 1 else "",
                 translated=sum(translated, Decimal(0)) if None not in translated else None,
                 consolidated=sum(translated, Decimal(0)) if None not in translated else None,
                 consolidates=all(v.consolidates for v in values))


@dataclass
class Row:
    key: str
    label: str
    depth: int
    parent: str = ""
    kind: str = "account"  # requirement (header), account, input, flow, dimension (Top UD), member
    unit: str = ""
    value: Value | None = None
    has_children: bool = False

    @property
    def amount(self):
        if self.value is None:
            return None
        return self.value.consolidated if self.value.consolidates else self.value.local


@dataclass
class _Item:
    fact: object
    unit: str  # the reporting unit: EUR for every currency
    translated: Decimal | None


def _item(f, rates):
    from calculations.working_conditions import EUR, to_eur

    if CURRENCY.match(f.unit or ""):
        return _Item(f, EUR, to_eur(f.amount, f.unit, rates))
    return _Item(f, f.unit, f.amount)


@dataclass
class _Cells:
    """The facts of one account, reporting unit and input kind."""
    account: str
    unit: str
    items: list = field(default_factory=list)

    def _summed(self, items):
        if not items:
            return None
        units = {i.fact.unit for i in items}
        translated = [i.translated for i in items]
        total = sum(translated, Decimal(0)) if None not in translated else None
        return Value(local=sum((i.fact.amount for i in items), Decimal(0)) if len(units) == 1 else None,
                     local_unit=units.pop() if len(units) == 1 else "", translated=total, consolidated=total,
                     consolidates=ac.config(self.account).is_consolidated)

    def _single(self, items, ratios, ud):
        conf = ac.config(self.account)
        value = items[0].fact.amount if len(items) == 1 else None
        node = ratios.get(ratio_key(self.account, ud, self.unit)) if ratios else None
        consolidated = node if node is not None else value
        if not conf.is_consolidated:
            return Value(local=value, local_unit=self.unit, consolidates=False)
        if value is None and consolidated is None:
            return None
        return Value(local=value, local_unit=self.unit, consolidated=consolidated, ratio=True)

    def total(self, ratios=None):
        summed = self._summed([i for i in self.items if summable(i.fact)])
        if summed is not None:
            return summed
        plain = [i for i in self.items if all(v == dim.NONE for k, v in i.fact.ud.items() if k != "ud5")]
        return self._single(plain, ratios, {})

    def by_member(self, ud, ratios=None):
        out, single = {}, {}
        for i in self.items:
            member = i.fact.ud.get(ud, dim.NONE)
            if member == dim.NONE:
                continue
            if summable(i.fact):
                out.setdefault(member, []).append(i)
            elif all(v == dim.NONE for k, v in i.fact.ud.items() if k not in ("ud5", ud)):
                single.setdefault(member, []).append(i)
        values = {m: self._summed(items) for m, items in out.items()}
        for m, items in single.items():
            if m not in values:
                v = self._single(items, ratios, {ud: m})
                if v is not None:
                    values[m] = v
        return values


def _ud_rows(ud, branch, values, parent, depth, prefix):
    """The rows of the allowed branch of one UD for one account. Members without a value are left out."""
    rows = []

    def walk(node, parent_key, d):
        if isinstance(node, str):
            if node in values:
                rows.append(Row(key=f"{prefix}-{node}", label=member_label(node), depth=d, parent=parent_key,
                                kind="member", value=values[node]))
            return values.get(node)
        key, children = node
        if children == "open":
            children = sorted(values)
        elif children == "hazard_classes":
            children = _hazard_ids()
        if not any(_has(c, values) for c in children):
            return None
        row = Row(key=f"{prefix}-{key}", label=member_label(key), depth=d, parent=parent_key, kind="member",
                  has_children=True)
        rows.append(row)
        found = [walk(c, row.key, d + 1) for c in children]
        row.value = _branch_total(found)
        return row.value

    if branch == ac.OPEN:
        for member in sorted(values):  # the members of a list of the group, without a total of their own
            rows.append(Row(key=f"{prefix}-{member}", label=member_label(member), depth=depth, parent=parent,
                            kind="member", value=values[member]))
        return rows, _branch_total(list(values.values()))
    node = next((ac._find(n, branch) for n in UD_TREES.get(ud, []) if ac._find(n, branch) is not None), branch)
    return rows, walk(node, parent, depth)


def _branch_total(values):
    values = [v for v in values if v is not None]
    if not values or any(v.ratio for v in values):
        return None  # shares and rates are not added up: the Top of a ratio is the account itself
    return _add(values)


def _has(node, values):
    if isinstance(node, str):
        return node in values
    key, children = node
    if isinstance(children, str):
        return bool(values) if children == "open" else any(m in values for m in _hazard_ids())
    return any(_has(c, values) for c in children)


def _hazard_ids():
    from disclosures.pollutants import hazard_classes

    return hazard_classes().ids


def _input_key(f):
    """The kind of an input: the question and the parts of its kind that are not a UD member (G1_4:within_terms)."""
    question, _, kind = f.method.partition(":")
    members = set(f.ud.values())
    parts = [p for p in kind.split(".") if p and p not in members]
    return f"{question}:{'.'.join(parts)}" if parts else question


def _input_label(key):
    question, _, kind = key.partition(":")
    for k in ([f"kind.{kind}"] if kind else []) + [f"q.{question}.title"]:
        try:
            return t("hierarchy.input", name=t(k))
        except MissingText:
            continue
    return t("hierarchy.input", name=key)


def build(facts, topic, rates=None, ratios=None):
    """The rows of one topic for the given facts (already limited to one node of the entity tree). rates: the
    Cornerstone units per USD (calculations.working_conditions.rates_for); ratios: the ratios of the node
    (facts.consolidation.node_ratios)."""
    rates = rates or {}
    cat = catalogue.load()
    items = [_item(f, rates) for f in facts if theme_of(f.datapoint) == topic and f.amount is not None]
    cells, inputs = {}, {}
    for i in items:
        if ac.is_input(i.fact):  # under the ratio row, per kind and unit
            inputs.setdefault(i.fact.datapoint, {}).setdefault((_input_key(i.fact), i.unit),
                                                               _Cells(i.fact.datapoint, i.unit)).items.append(i)
        else:
            cells.setdefault((i.fact.datapoint, i.unit), _Cells(i.fact.datapoint, i.unit)).items.append(i)
    units = {}
    for datapoint, unit in cells:
        if unit not in units.setdefault(datapoint, []):
            units[datapoint].append(unit)
    for datapoint in inputs:
        units.setdefault(datapoint, [""])  # only inputs: one row without a value yet
    children_of = dict(ACCOUNT_CHILDREN)
    child_ids = {c for cs in children_of.values() for c in cs}
    flow_items = [i for i in items if i.fact.method in {q for f in FLOWS.values() for q in f.values()}]

    def value(account, unit):
        own = cells.get((account, unit))
        if own is not None:
            v = own.total(ratios)
            if v is not None:
                return v
        return _add([value(c, unit) for c in children_of.get(account, ())])

    def account_units(account):
        if account in units:
            out = list(units[account])
        else:
            out = []
            for c in children_of.get(account, ()):
                out += [u for u in account_units(c) if u not in out]
        return [u for u in out if account not in TOOL_UNITS or u == TOOL_UNITS[account]]

    rows = []

    def name_of(account):
        return t(f"hierarchy.account.{account}") if account in TOOL_ACCOUNTS else cat.datapoint(account)["name"]

    def add_dimensions(cell, key, depth):
        for ud, branch in ac.config(cell.account).dimensions.items():
            values = cell.by_member(ud, ratios)
            if not values or ud == "ud5" and set(values) == {"consolidated_group"}:
                continue  # one member only: no breakdown to show
            header = Row(key=f"{key}|{ud}", label=t("hierarchy.top", dimension=t(f"facts.col.{ud}")),
                         depth=depth, parent=key, kind="dimension", has_children=True)
            rows.append(header)
            ud_rows, top = _ud_rows(ud, branch, values, header.key, depth + 1, header.key)
            rows.extend(ud_rows)
            header.value = top if top is not None else cell.total(ratios)

    def add_flow(account, unit, key, depth, closing):
        if account not in FLOWS or closing is None or closing.local is None:
            return
        entities = {i.fact.entity for i in cells[(account, unit)].items} if (account, unit) in cells else set()
        parts = {}
        for member, question in FLOWS[account].items():
            found = [i for i in flow_items if i.fact.method == question and i.unit == unit]
            if {i.fact.entity for i in found} != entities:
                return  # an entity under the node gave no opening or leavers: no flow
            parts[member] = sum((i.fact.amount for i in found), Decimal(0))
        other = closing.local - parts["opening"] + parts["leavers"]
        header = Row(key=f"{key}|flow", label=t("hierarchy.flow.top"), depth=depth, parent=key, kind="dimension",
                     has_children=True, value=closing)
        rows.append(header)
        for member, amount in (("opening", parts["opening"]), ("other_movements", other),
                               ("leavers", -parts["leavers"]), ("closing", closing.local)):
            rows.append(Row(key=f"{header.key}-{member}", label=t(f"hierarchy.flow.{member}"), depth=depth + 1,
                            parent=header.key, kind="flow", unit=unit,
                            value=Value(local=amount, local_unit=unit, translated=amount, consolidated=amount)))

    def add_account(account, parent, depth):
        for unit in account_units(account):
            add_account_unit(account, unit, parent, depth)

    def add_account_unit(account, unit, parent, depth):
        key = f"{parent}/{account}|{unit}"
        row = Row(key=key, label=name_of(account), depth=depth, parent=parent, unit=unit, value=value(account, unit))
        rows.append(row)
        start = len(rows)
        own = cells.get((account, unit))
        if own is not None:
            add_dimensions(own, key, depth + 1)
        add_flow(account, unit, key, depth + 1, row.value)
        first = unit == account_units(account)[0]
        for (input_key, input_unit), cell in sorted(inputs.get(account, {}).items()) if first else ():
            input_row = Row(key=f"{key}|in-{input_key}|{input_unit}", label=_input_label(input_key), depth=depth + 1,
                            parent=key, kind="input", unit=input_unit, value=cell.total(ratios))
            rows.append(input_row)
            before = len(rows)
            add_dimensions(cell, input_row.key, depth + 2)
            input_row.has_children = len(rows) > before
        for child in children_of.get(account, ()):
            if unit in account_units(child):
                add_account_unit(child, unit, key, depth + 1)
        row.has_children = len(rows) > start

    for dr in next(tp for tp in cat.topics if tp["code"] == topic)["disclosure_requirements"]:
        accounts = [tool for tool, code in TOOL_ACCOUNTS.items() if code == dr["code"]]
        accounts += [d["id"] for d in cat.datapoints if d["dr"] == dr["code"] and d["topic"] == topic and d["id"] not in child_ids]
        accounts = [a for a in accounts if account_units(a)]
        if not accounts:
            continue
        header = Row(key=dr["code"], label=f'{dr["code"]} {dr["title"]}', depth=0, kind="requirement", has_children=True)
        rows.append(header)
        for account in accounts:
            add_account(account, header.key, 1)
    return rows


def topics_with_numbers(facts):
    seen = []
    for f in facts:
        if f.amount is not None and theme_of(f.datapoint) not in seen:
            seen.append(theme_of(f.datapoint))
    from .compare import theme_order

    return sorted(seen, key=theme_order)
