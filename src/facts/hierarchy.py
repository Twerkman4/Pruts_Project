"""Account and dimension trees like OneStream (step 47, SPEC 5.1). A read model on the fact layer: it stores nothing.

The account dimension is the datapoints of the official catalogue, grouped per topic under their disclosure
requirements. A parent account is the sum of its children where the ESRS builds it up (ACCOUNT_CHILDREN); a parent
with summable facts of its own shows those (for example E1-7_01, which also holds energy that is not split yet).

Each user-defined dimension has a tree with totals (UD_TREES). Members without a total (pollutants, supplier
categories) are listed as they are. Only summable facts add up (facts.xlsx.summable); a share, rate or average is
shown only where it has one value. Exact decimals."""

from dataclasses import dataclass, field
from decimal import Decimal

from core.texts import MissingText, t
from esrs import catalogue

from . import dimensions as dim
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

# UD trees: dimension -> [(total key, children)]; a child may itself be a (key, children) group.
UD_TREES = {
    "ud1": [("total_gender", ["male", "female", "other", "not_reported"]),
            ("total_energy_carrier", ["electricity", "own_generation", "natural_gas", "heat", "lpg", "diesel", "petrol",
                                      "heating_oil", "other_fuel"])],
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
class Row:
    key: str
    label: str
    depth: int
    parent: str = ""
    kind: str = "account"  # requirement (header), account, dimension (header "By ..."), member
    unit: str = ""
    amount: Decimal | None = None
    has_children: bool = False


@dataclass
class _Cells:
    """The summable amounts of one account and unit, and the single value of a non-summable account."""
    facts: list = field(default_factory=list)

    def total(self):
        sums = [f.amount for f in self.facts if summable(f)]
        if sums:
            return sum(sums, Decimal(0))
        values = [f.amount for f in self.facts if all(v == dim.NONE for k, v in f.ud.items() if k != "ud5")]
        return values[0] if len(values) == 1 else None

    def by_member(self, ud):
        out = {}
        for f in self.facts:
            if not summable(f):
                continue
            member = f.ud.get(ud, dim.NONE)
            if member != dim.NONE:
                out[member] = out.get(member, Decimal(0)) + f.amount
        return out


def _ud_rows(ud, values, parent, depth, prefix):
    """The tree rows of one UD for one account: totals over their members; members without a value are left out."""
    rows = []
    used = set(values)

    def walk(node, parent_key, d):
        if isinstance(node, str):
            if node in values:
                rows.append(Row(key=f"{prefix}-{node}", label=member_label(node), depth=d, parent=parent_key, kind="member",
                                amount=values[node]))
            return values.get(node)
        key, children = node
        if children == "open":
            children = sorted(m for m in used)
        elif children == "hazard_classes":
            from disclosures.pollutants import hazard_classes

            children = hazard_classes().ids
        if not any(_has(c, values) for c in children):
            return None
        row = Row(key=f"{prefix}-{key}", label=member_label(key), depth=d, parent=parent_key, kind="member",
                  has_children=True)
        rows.append(row)
        found = [v for v in (walk(c, row.key, d + 1) for c in children) if v is not None]
        row.amount = sum(found, Decimal(0)) if found else None
        return row.amount

    trees = UD_TREES.get(ud, [])
    in_tree = set()
    for node in trees:
        in_tree |= _members(node, used)
        walk(node, parent, depth)
    for member in sorted(used - in_tree):  # members without a total (pollutants, supplier categories)
        rows.append(Row(key=f"{prefix}-{member}", label=member_label(member), depth=depth, parent=parent, kind="member",
                        amount=values[member]))
    return rows


def _members(node, used):
    if isinstance(node, str):
        return {node}
    key, children = node
    if children == "open":
        return set(used)  # open members: every member of the facts
    if children == "hazard_classes":
        return set(_hazard_ids())
    return set().union(*(_members(c, used) for c in children))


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


def build(facts, topic):
    """The rows of one topic for the given facts (already limited to one node of the entity tree)."""
    cat = catalogue.load()
    topic_facts = [f for f in facts if theme_of(f.datapoint) == topic and f.amount is not None]
    cells = {}
    for f in topic_facts:
        cells.setdefault((f.datapoint, f.unit), _Cells()).facts.append(f)
    units = {}
    for datapoint, unit in cells:
        units.setdefault(datapoint, []).append(unit)
    children_of = {p: c for p, c in ACCOUNT_CHILDREN.items()}
    child_ids = {c for cs in children_of.values() for c in cs}

    def amount(account, unit):
        own = cells.get((account, unit))
        if own is not None and own.total() is not None:
            return own.total()
        found = [amount(c, unit) for c in children_of.get(account, ())]
        found = [v for v in found if v is not None]
        return sum(found, Decimal(0)) if found else None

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

    def add_account(account, parent, depth):
        for unit in account_units(account):
            add_account_unit(account, unit, parent, depth)

    def add_account_unit(account, unit, parent, depth):
        name = name_of(account)
        key = f"{parent}/{account}|{unit}"
        row = Row(key=key, label=name, depth=depth, parent=parent, unit=unit, amount=amount(account, unit))
        rows.append(row)
        start = len(rows)
        own = cells.get((account, unit))
        if own is not None:
            for ud in dim.USER_DEFINED:
                values = own.by_member(ud)
                if not values or ud == "ud5" and set(values) == {"consolidated_group"}:
                    continue  # one member only: no breakdown to show
                header = Row(key=f"{key}|{ud}", label=t("hierarchy.by", dimension=t(f"facts.col.{ud}")),
                             depth=depth + 1, parent=key, kind="dimension", has_children=True)
                rows.append(header)
                rows.extend(_ud_rows(ud, values, header.key, depth + 2, header.key))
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
