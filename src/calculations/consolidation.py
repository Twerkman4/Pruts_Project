"""Consolidation of stored results along the consolidation tree (SPEC 5.1). Deterministic code, exact decimals.

Subsidiaries count for 100% (financial control, as ESRS E1; owner decision 10 December 2026). The ownership share of
an entity is information only and is not applied here. There are no eliminations: intercompany flows are kept out of
the input (SPEC 6.3)."""

from dataclasses import dataclass

from . import services


@dataclass
class Totals:
    emissions: dict  # services.summary(): tonnes per scope and method, and the open lines
    energy: dict  # services.energy_summary(): total, renewable, per carrier, open lines


def totals(emissions, energy, supplier_site_ids=frozenset()) -> Totals:
    """Totals of any selection of result rows: one entity, a sub-consolidation or the whole group."""
    return Totals(services.summary(emissions), services.energy_summary(energy, supplier_site_ids))


def per_structure(group, emissions, energy, run, supplier_site_ids=frozenset()):
    """Rows in the order of the consolidation tree: each sub-consolidation with the totals of every entity under it,
    then its entities. Every sum uses totals(), the same code as the group total."""
    from tenancy.structure import descendant_unit_ids, tree

    with_results = {r.entity_id for r in emissions}
    rows = []
    for row in tree(group, group.entities.filter(id__in=with_results).order_by("name")):
        if "unit" in row:
            ids = set(group.entities.filter(unit_id__in=descendant_unit_ids(row["unit"]), id__in=with_results)
                      .values_list("id", flat=True))
            if not ids:
                continue
            rows.append({"unit": row["unit"], "depth": row["depth"],
                         "totals": totals([r for r in emissions if r.entity_id in ids],
                                          [e for e in energy if e.entity_id in ids], supplier_site_ids)})
        else:
            entity = row["entity"]
            rows.append({"entity": entity, "depth": row["depth"], "submitted": entity.id in run.submitted_entities,
                         "totals": totals([r for r in emissions if r.entity_id == entity.id],
                                          [e for e in energy if e.entity_id == entity.id], supplier_site_ids)})
    return rows
