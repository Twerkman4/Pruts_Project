"""The four blocks of the administration area (SPEC 8, step 40), in one place for the start page and the menu.

The blocks follow the pattern of common consolidation packages: dimensions, security, application settings and
metadata. Each link names the action that decides whether the user sees it; the screens themselves check again.
"""

from dataclasses import dataclass

from django.urls import reverse

from access.policy import Action, decide

# (block key, [(link key, url name, action that shows the link)])
BLOCKS = [
    ("dimensions", [
        ("entities", "tenancy:entity_list", Action.MANAGE_ENTITIES),
        ("structure", "tenancy:structure", Action.MANAGE_ENTITIES),
        ("periods", "tenancy:period_list", Action.MANAGE_PERIODS),
        ("dimensions", "administration:dimensions", Action.MANAGE_ENTITIES),
    ]),
    ("security", [
        ("users", "tenancy:user_list", Action.MANAGE_USERS),
        ("roles", "administration:roles", Action.MANAGE_USERS),
        ("audit_log", "audit:audit_log", Action.VIEW_AUDIT_LOG),
    ]),
    ("settings", [
        ("group_settings", "administration:group_settings", Action.MANAGE_USERS),
        ("phase_in", "esrs:overview", Action.MANAGE_PHASE_IN),
        ("thresholds", "materiality:overview", Action.MANAGE_USERS),
    ]),
    ("metadata", [
        ("catalogue", "administration:catalogue", Action.MANAGE_USERS),
        ("datapoints", "administration:datapoints", Action.MANAGE_USERS),
        ("lists", "administration:lists", Action.MANAGE_USERS),
    ]),
]

# The lists of the group (SPEC 5.8 to 5.10, 6.3). They stay on the page of their topic; the area links there.
GROUP_LISTS = [
    ("spend_categories", "E1", "scope3:overview", None),
    ("pollutants", "E2", "disclosures:overview", "E2"),
    ("key_materials", "E5", "disclosures:overview", "E5"),
    ("key_products", "E5", "disclosures:overview", "E5"),
    ("regions", "S1", "disclosures:overview", "S1"),
    ("supplier_categories", "G1", "disclosures:overview", "G1"),
]


@dataclass(frozen=True)
class Link:
    key: str
    label: str
    help: str
    url: str


def blocks_for(user, group):
    """The blocks and links this user may open, in menu order. A block without links is left out."""
    result = []
    for block, links in BLOCKS:
        allowed = [Link(key, f"admin.link.{key}", f"admin.link.{key}.help", reverse(name, args=[group.id]))
                   for key, name, action in links if decide(user, action, group)]
        if allowed:
            result.append((block, allowed))
    return result


def may_open(user, group):
    """The area is for the group admin and, for the audit log only, the auditor."""
    return bool(decide(user, Action.MANAGE_USERS, group) or decide(user, Action.VIEW_AUDIT_LOG, group))


def group_lists(group):
    return [{"key": key, "topic": topic,
             "url": reverse(name, args=[group.id] if arg is None else [group.id, arg])}
            for key, topic, name, arg in GROUP_LISTS]


def in_area(group, path):
    """The pages of the administration area: its own pages, the group admin screens and the audit log."""
    prefixes = [reverse("administration:home", args=[group.id]), reverse("tenancy:entity_list", args=[group.id]).removesuffix("entities/"),
                reverse("audit:audit_log", args=[group.id])]
    return any(path.startswith(p) for p in prefixes)
