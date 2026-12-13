"""The account catalogue (step 48, SPEC 5.1): how each account (datapoint) consolidates, like in OneStream.

Set in the tool, as a version; nobody edits it on screen. Per account:
- account type: flow (an amount or quantity over the period), stock (a balance at the end date, such as a headcount),
  ratio (a percentage, rate or average) or text. The type follows the data type of the official list; the stocks and
  the ratios without a percent data type are fixed exceptions here;
- is consolidated: no for text, dates and years;
- is intercompany: always no, because intercompany stays out of the input (SPEC 6.3);
- FX rate: average for money over the period, closing for money at the end date. Cornerstone has one rate per year
  (SPEC 6.3), so both use that rate and there is no translation difference (CTA);
- the dimension constraints: the UDs an account may use and the one branch of each UD (a total of
  facts.hierarchy.UD_TREES, one member, or OPEN for the members of a list of the group)."""

from dataclasses import dataclass, field
from functools import lru_cache

from esrs import catalogue

from . import dimensions as dim

VERSION = "1 (13 December 2026)"

FLOW, STOCK, RATIO, TEXT = "flow", "stock", "ratio", "text"
AVERAGE, CLOSING = "average", "closing"
OPEN = "open"  # members from a list of the group (pollutants, key materials, supplier categories)
RATIO_UNITS = {"percent", "rate", "ratio"}

TEXT_TYPES = {"narrative", "semi-narrative", "semi-narrative, narrative", "**", "date", "gYear", "gyear",
              "GDR-P", "GDR-A", "GDR-T"}
NOT_CONSOLIDATED_TYPES = TEXT_TYPES
# Balances at the end date (head counts; carrying amounts of assets and liabilities).
STOCK_ACCOUNTS = {"ESRS26_S1-5_01", "ESRS26_S1-5_02", "ESRS26_S1-5_03", "ESRS26_S1-5_04", "ESRS26_S1-5_05",
                  "ESRS26_S1-6_01", "ESRS26_S1-8_01", "ESRS26_E1-11_01", "ESRS26_E1-11_04", "ESRS26_E1-11_05",
                  "ESRS26_E1-11_07", "ESRS26_E1-11_08", "ESRS26_E1-11_13"}
# Averages, intensities and terms in days: they do not add up, like a percentage.
RATIO_ACCOUNTS = {"ESRS26_S1-12_02", "ESRS26_E1-10_02", "ESRS26_G1-6_02", "ESRS26_G1-6_03",
                  *(f"ESRS26_E1-6_{n:02d}" for n in range(6, 11))}
# Accounts whose inputs are amounts of money although the account itself is not (gross pay of the pay gap, S1_20).
MONEY_INPUT_ACCOUNTS = {"ESRS26_S1-15_01"}

COMMON = {"ud3": "total_time_horizon", "ud5": "total_consolidation_scope"}
TOPIC_DIMENSIONS = {
    "E1": {"ud1": "total_energy_carrier"},
    "E2": {"ud2": "total_hazard_class"},
    "E5": {"ud2": "total_hazardousness", "ud6": "total_key_materials", "ud7": "total_treatment"},
    "S1": {"ud1": "total_gender", "ud2": "total_contract"},
    "G1": {"ud2": "total_recipient", "ud8": OPEN},
}
ACCOUNT_DIMENSIONS = {  # account (or prefix ending in _) -> UD -> branch; None takes the UD away
    "ESRS26_E1-8_01": {"ud1": None, "ud4": "scope1"},
    "ESRS26_E1-8_03": {"ud1": None, "ud4": "scope2_location"},
    "ESRS26_E1-8_04": {"ud1": None, "ud4": "scope2_market"},
    "ESRS26_E1-8_05": {"ud1": None, "ud4": "total_scope3"},
    **{f"ESRS26_E2-4_{n:02d}": {"ud2": OPEN} for n in (1, 2, 3)},  # amount per material pollutant (step 30a)
    "ESRS26_S1-13_": {"ud2": "total_worker_type"},  # health and safety per worker type (step 27b)
}


@dataclass(frozen=True)
class AccountConfig:
    account: str
    account_type: str
    is_consolidated: bool
    fx_rate: str | None
    dimensions: dict = field(default_factory=dict)  # ud -> branch
    is_intercompany: bool = False


def _type_of(account, data_type):
    if data_type in TEXT_TYPES:
        return TEXT
    if account in STOCK_ACCOUNTS:
        return STOCK
    if data_type == "percent" or account in RATIO_ACCOUNTS:
        return RATIO
    return FLOW


def _dimensions(account, topic):
    out = {**COMMON, **TOPIC_DIMENSIONS.get(topic, {})}
    for key, override in ACCOUNT_DIMENSIONS.items():
        if account == key or key.endswith("_") and account.startswith(key):
            out.update(override)
    return {ud: branch for ud, branch in out.items() if branch is not None}


@lru_cache(maxsize=None)
def config(account) -> AccountConfig:
    """The configuration of one account. Tool accounts (totals of step 46 and 47) are flows without a datapoint."""
    from .xlsx import theme_of

    try:
        d = catalogue.load().datapoint(account)
    except KeyError:
        return AccountConfig(account=account, account_type=FLOW, is_consolidated=True, fx_rate=None,
                             dimensions=_dimensions(account, "E1"))
    account_type = _type_of(account, d["data_type"])
    money = "monetary" in d["data_type"] or account in MONEY_INPUT_ACCOUNTS
    fx = (CLOSING if account_type == STOCK else AVERAGE) if money else None
    return AccountConfig(account=account, account_type=account_type,
                         is_consolidated=d["data_type"] not in NOT_CONSOLIDATED_TYPES, fx_rate=fx,
                         dimensions=_dimensions(account, theme_of(account)))


def branch_members(ud, branch):
    """The members of a branch: a set, or OPEN for any member of a list of the group."""
    from .hierarchy import UD_TREES, _hazard_ids

    if branch == OPEN:
        return OPEN
    for node in UD_TREES.get(ud, []):
        found = _find(node, branch)
        if found is not None:
            return _leaves(found, _hazard_ids)
    return {branch}  # one member as its own branch (for example scope1)


def _find(node, key):
    if isinstance(node, str):
        return node if node == key else None
    name, children = node
    if name == key:
        return node
    if isinstance(children, str):
        return None
    for c in children:
        found = _find(c, key)
        if found is not None:
            return found
    return None


def _leaves(node, hazard_ids):
    if isinstance(node, str):
        return {node}
    _, children = node
    if children == OPEN:
        return OPEN
    if children == "hazard_classes":
        return set(hazard_ids())
    out = set()
    for c in children:
        out |= _leaves(c, hazard_ids)
    return out


def allowed(account, ud, member):
    branch = config(account).dimensions.get(ud)
    if branch is None:
        return False
    members = branch_members(ud, branch)
    return members == OPEN or member in members


def violations(facts):
    """Facts that use a UD or a member that their account does not allow: (line, ud, member)."""
    out = []
    for f in facts:
        for ud in dim.USER_DEFINED:
            member = f.ud.get(ud, dim.NONE)
            if member != dim.NONE and not allowed(f.datapoint, ud, member):
                out.append((f.line, ud, member))
    return out


def is_input(fact):
    """An input of a ratio account (for example the invoices of G1-6_04): added up per kind, never with other kinds."""
    from .xlsx import summable

    return summable(fact) and config(fact.datapoint).account_type == RATIO
