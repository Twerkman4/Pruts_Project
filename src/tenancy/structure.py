"""Read helpers for the consolidation tree (SPEC 5.1). Nothing here changes data."""

from .models import ConsolidationUnit


def descendant_unit_ids(unit):
    """The unit itself and every unit under it, at any depth."""
    children = {}
    for u in ConsolidationUnit.objects.filter(group_id=unit.group_id).values("id", "parent_id"):
        children.setdefault(u["parent_id"], []).append(u["id"])
    out, todo = set(), [unit.id]
    while todo:
        current = todo.pop()
        if current not in out:
            out.add(current)
            todo.extend(children.get(current, []))
    return out


def entity_ids_in_units(group, unit_ids):
    """Entities of the group that sit in one of the units or anywhere under them."""
    if not unit_ids:
        return set()
    all_ids = set()
    for unit in ConsolidationUnit.objects.filter(group=group, id__in=unit_ids):
        all_ids |= descendant_unit_ids(unit)
    return set(group.entities.filter(unit_id__in=all_ids).values_list("id", flat=True))


def tree(group, entities=None):
    """Rows for showing the tree top down: each row has a unit or an entity and its depth.
    `entities` limits the entities shown (for example to active ones); units are always shown."""
    units = list(ConsolidationUnit.objects.filter(group=group).order_by("name"))
    entities = list(entities if entities is not None else group.entities.order_by("name"))
    by_parent, by_unit = {}, {}
    for u in units:
        by_parent.setdefault(u.parent_id, []).append(u)
    for e in entities:
        by_unit.setdefault(e.unit_id, []).append(e)
    rows = []

    names = {u.id: u.name for u in units}

    def walk(parent_id, depth):
        # The holding with its own data (an entity with the name of its sub-consolidation) comes first (step 45)
        own = [e for e in by_unit.get(parent_id, []) if e.name == names.get(parent_id)]
        for e in own:
            rows.append({"entity": e, "depth": depth, "holding": True})
        for u in by_parent.get(parent_id, []):
            rows.append({"unit": u, "depth": depth})
            walk(u.id, depth + 1)
        for e in by_unit.get(parent_id, []):
            if e not in own:
                rows.append({"entity": e, "depth": depth})

    walk(None, 0)
    return rows


def dma_coverage(unit):
    """The sub-consolidations and entities whose DMA is the DMA of this DMA scope (step 85b): everything under it and
    under the sub-consolidations that follow it (DMA from), except what sits in a DMA scope inside it and the entities
    with their own DMA. Read only. Returns two sets of ids."""
    from .models import UnitProcess

    units = {u.id: u for u in ConsolidationUnit.objects.filter(group_id=unit.group_id)}
    children = {}
    for u in units.values():
        children.setdefault(u.parent_id, []).append(u.id)
    covered = set()

    def walk(root_id):
        todo = [root_id]
        while todo:
            current = todo.pop()
            if current in covered:
                continue
            covered.add(current)
            for child in children.get(current, []):
                if units[child].process != UnitProcess.DMA_SCOPE:  # a DMA scope inside has its own DMA
                    todo.append(child)

    walk(unit.id)
    for u in units.values():
        if u.dma_from_id == unit.id and u.id not in covered:
            walk(u.id)
    entity_ids = set(
        ConsolidationUnit.objects.get(pk=unit.pk).group.entities.filter(unit_id__in=covered, own_dma=False)
        .values_list("id", flat=True)
    )
    return covered, entity_ids


def entities_without_dma_scope(group):
    """Active entities that no DMA scope covers and that have no DMA of their own (SPEC 5.1, steps 82 and 85b). Empty as
    long as the group has neither a DMA scope nor an entity with its own DMA: a group that does not use the feature gets
    no warning. Read only."""
    from .models import UnitProcess

    units = {u.id: u for u in ConsolidationUnit.objects.filter(group=group)}
    entities = list(group.entities.filter(is_active=True).order_by("name"))
    if not any(u.process == UnitProcess.DMA_SCOPE for u in units.values()) and not any(e.own_dma for e in entities):
        return []
    out = []
    for entity in entities:
        node, covered = units.get(entity.unit_id), entity.own_dma
        while node is not None and not covered:
            covered = node.process == UnitProcess.DMA_SCOPE or node.dma_from_id is not None
            node = units.get(node.parent_id)
        if not covered:
            out.append(entity)
    return out
