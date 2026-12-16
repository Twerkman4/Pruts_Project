"""The node in view (POV) and what the left menu shows for it (SPEC 8, step 83).

Three levels, as in the structure (SPEC 5.1, step 82): the group is the group report, a sub-consolidation is a DMA scope
or only adds up, an entity gives detailed information. The choice of a node only changes what is shown. The access
rules stay in `access.policy`; a node the user may not see is never offered and is refused on the server."""

from dataclasses import dataclass

from django.urls import reverse

from tenancy.models import ConsolidationUnit, Entity
from tenancy.structure import descendant_unit_ids, tree

GROUP, UNIT, ENTITY = "g", "u", "e"
LEVEL_GROUP, LEVEL_DMA, LEVEL_SUM, LEVEL_ENTITY = "group_report", "dma_scope", "adds_up", "entity"


@dataclass(frozen=True)
class Node:
    kind: str
    obj: object  # ReportingGroup, ConsolidationUnit or Entity
    group: object

    @property
    def key(self):
        return GROUP if self.kind == GROUP else f"{self.kind}{self.obj.pk}"

    @property
    def level(self):
        if self.kind == GROUP:
            return LEVEL_GROUP
        if self.kind == ENTITY:
            return LEVEL_ENTITY
        return LEVEL_DMA if self.obj.is_dma_scope else LEVEL_SUM

    @property
    def label(self):
        return self.obj.label if self.kind != GROUP else (f"{self.obj.code} {self.obj.name}" if self.obj.code else self.obj.name)

    @property
    def cons_label(self):
        """The name of a node that adds up, with its code and '(cons)' (SPEC 5.1, step 45)."""
        from core.texts import t

        if self.kind == ENTITY:
            return self.label
        name = t("consolidation.cons_name", name=self.obj.name)
        return f"{self.obj.code} {name}" if self.obj.code else name

    @property
    def url(self):
        if self.kind == GROUP:
            return reverse("core:home")
        if self.kind == UNIT:
            return reverse("core:unit_overview", args=[self.obj.pk])
        return reverse("submissions:entity_detail", args=[self.obj.pk])


def node_from_key(group, key):
    """The node of the group for a key ('g', 'u12', 'e5'), or None when there is no such node in this group."""
    key = (key or "").strip()
    if key == GROUP:
        return Node(GROUP, group, group)
    if key[:1] in (UNIT, ENTITY) and key[1:].isdigit():
        model = ConsolidationUnit if key[0] == UNIT else Entity
        obj = model.objects.filter(group=group, pk=int(key[1:])).first()
        if obj is not None:
            return Node(key[0], obj, group)
    return None


def parent_of(node):
    """The node one level up, or None for the group."""
    if node.kind == GROUP:
        return None
    parent_unit = node.obj.unit if node.kind == ENTITY else node.obj.parent
    return Node(UNIT, parent_unit, node.group) if parent_unit is not None else Node(GROUP, node.group, node.group)


def path_of(node):
    """The nodes from the group down to this node."""
    out = [node]
    while (up := parent_of(out[0])) is not None:
        out.insert(0, up)
    return out


def entities_under(node):
    """Entities in a node: for the group all of them, for a sub-consolidation those under it at any depth."""
    if node.kind == ENTITY:
        return [node.obj]
    if node.kind == GROUP:
        return list(node.group.entities.order_by("name"))
    ids = descendant_unit_ids(node.obj)
    return list(node.group.entities.filter(unit_id__in=ids).order_by("name"))


def dma_scopes(group):
    """The sub-consolidations that are a DMA scope, in tree order."""
    return [r["unit"] for r in tree(group) if "unit" in r and r["unit"].is_dma_scope]


def pov_options(group, visible_entities, selected, group_role):
    """The choices of the POV selector: the tree for a group role, only the own entities otherwise."""
    options = []
    if group_role:
        options.append({"key": GROUP, "label": Node(GROUP, group, group).cons_label, "depth": 0, "level": LEVEL_GROUP})
        visible = {e.pk for e in visible_entities}
        for row in tree(group):
            if "unit" in row:
                node = Node(UNIT, row["unit"], group)
                options.append({"key": node.key, "label": node.cons_label, "depth": row["depth"] + 1, "level": node.level})
            elif row["entity"].pk in visible:
                node = Node(ENTITY, row["entity"], group)
                options.append({"key": node.key, "label": node.label, "depth": row["depth"] + 1, "level": LEVEL_ENTITY})
    else:
        options = [{"key": f"e{e.pk}", "label": e.label, "depth": 0, "level": LEVEL_ENTITY} for e in visible_entities]
    for option in options:
        option["selected"] = option["key"] == selected
    return options


def card_for(node):
    """The context card at the top of the menu: the path with a link per step, the level and the way up."""
    nodes = path_of(node)
    up = parent_of(node)
    return {
        "path": [{"label": n.cons_label if n.kind != ENTITY else n.label, "url": n.url, "current": n.key == node.key and n.kind == node.kind}
                 for n in nodes],
        "level": f"workflow.level.{node.level}",
        "up": {"label": up.cons_label, "url": up.url} if up is not None else None,
    }
