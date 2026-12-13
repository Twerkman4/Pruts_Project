"""GHG accounts like OneStream (step 46, SPEC 6.6): an account tree of the stored results of one calculation run.

Scope 1, scope 2 location-based, scope 2 market-based and scope 3 are parent accounts; under scope 1 and 2 the
sources (question and kind), under scope 3 the categories 1 to 15 and under each category the group's spend
categories (or the fuel sources of category 3). Every parent is the sum of the accounts under it; the two totals on top
are scope 1 + scope 2 (location-based or market-based) + scope 3. Only lines with status ok count; open lines are
counted per account. An account without an ok line has no value (shown as a dash), never 0. Exact decimals."""

from dataclasses import dataclass, field
from decimal import Decimal

from core.texts import t

KG_PER_TONNE = Decimal("1000")
TOTALS = (("total_location", "scope2_location"), ("total_market", "scope2_market"))
SCOPES = (("scope1", 1, "direct"), ("scope2_location", 2, "location_based"), ("scope2_market", 2, "market_based"),
          ("scope3", 3, None))


@dataclass
class Account:
    key: str
    label: str
    depth: int
    parent: str = ""
    is_parent: bool = False
    is_total: bool = False
    kg: Decimal | None = None
    open: int = 0
    children: list = field(default_factory=list)

    @property
    def tonnes(self):
        return None if self.kg is None else self.kg / KG_PER_TONNE

    def add(self, row):
        if row.status == "ok":
            self.kg = (self.kg or Decimal(0)) + row.kg_co2e
        else:
            self.open += 1


def _source_label(row):
    from datarequests.kinds import label

    text = t(f"q.{row.current_question_key}.title")
    return f"{text} · {label(row.kind)}" if row.kind else text


def _leaf(row):
    if row.spend_line_id:
        category = row.spend_line.spend_category
        return f"spend{category.id}", category.name
    return f"q{row.current_question_key}-{row.kind}", _source_label(row)


def build(emissions):
    """The accounts in tree order (parents before their children). `emissions` are EmissionResult rows of one run,
    already limited to the entities of the chosen node."""
    nodes = {}
    out = []

    def node(key, label, depth, parent="", is_parent=True):
        if key not in nodes:
            nodes[key] = Account(key=key, label=label, depth=depth, parent=parent, is_parent=is_parent)
            if parent:
                nodes[parent].children.append(nodes[key])
        return nodes[key]

    tops = [node(key, t(f"accounts.{key}"), 0) for key, _, _ in SCOPES]
    for row in emissions:
        for key, scope, method in SCOPES:
            if row.scope != scope or (method and row.method != method):
                continue
            top = nodes[key]
            top.add(row)
            parent = top
            if scope == 3:
                number = row.scope3_category
                parent = node(f"cat{number}", t("accounts.category", number=number, name=t(f"scope3.category.{number}")),
                              1, key)
                parent.add(row)
            leaf_key, leaf_label = _leaf(row)
            leaf = node(f"{parent.key}-{leaf_key}", leaf_label, parent.depth + 1, parent.key, is_parent=False)
            leaf.add(row)

    def walk(account):
        out.append(account)
        for child in sorted(account.children, key=_order):
            walk(child)

    totals = []
    for key, scope2 in TOTALS:
        total = Account(key=key, label=t(f"accounts.{key}"), depth=0, is_total=True)
        parts = [nodes["scope1"], nodes[scope2], nodes["scope3"]]
        given = [p.kg for p in parts if p.kg is not None]
        total.kg = sum(given, Decimal(0)) if given else None
        total.open = sum(p.open for p in parts)
        totals.append(total)
    for top in tops:
        walk(top)
    return totals + out


def _order(account):
    if account.key.startswith("cat") and account.key[3:].isdigit():  # a scope 3 category, by its number
        return (0, int(account.key[3:]), "")
    return (1, 0, account.label.lower())


def values(emissions):
    """key -> tonnes (or None) for one node of the entity tree; the same accounts as build()."""
    return {a.key: a.tonnes for a in build(emissions)}
