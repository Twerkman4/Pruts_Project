"""Ratios per node of the entity tree (step 48, SPEC 5.1). A ratio does not add up: at a node the tool calculates it
again over the entities under the node, with the same calculation modules as for one entity (numerators and
denominators first, then divide). Deterministic code, exact decimals, nothing stored.

The result is keyed like the account tree: (datapoint, ((ud, member), ...), unit), without UD5."""

from calculations import eea


def key(datapoint, ud, unit):
    return datapoint, tuple(sorted((k, v) for k, v in ud.items() if k != "ud5")), unit


def node_ratios(period, entities):
    """The ratio values of the selection of entities. Entities without answers take no part (as in the modules)."""
    from calculations import business_conduct as bc
    from calculations import waste
    from calculations import working_conditions as wc
    from calculations import workforce
    from datarequests.services import request_for

    from .account_catalogue import RATIO, RATIO_UNITS, config
    from .services import conditions_values, conduct_values, waste_shares

    out = {}
    request = request_for(period)
    if request is None or not entities:
        return out

    def put(datapoint, ud, unit, amount):
        if amount is not None and (unit in RATIO_UNITS or config(datapoint).account_type == RATIO):
            out[key(datapoint, ud, unit)] = amount

    rows = workforce.entities(request, entities)
    if rows:
        all_ = workforce.totals(rows)
        put(workforce.DATAPOINTS["turnover"], {}, "percent", all_.turnover)
        put(workforce.DATAPOINTS["bargaining"], {}, "percent", all_.bargaining)
        in_eea = [r for r in rows if eea.is_eea(r.country)]
        outside = [r for r in rows if not eea.is_eea(r.country)]
        if in_eea:  # S1-7 paragraphs 24 (b) and 25 (a): EEA countries only
            put(workforce.DATAPOINTS["bargaining_eea"], {}, "percent", workforce.totals(in_eea).bargaining)
            put(workforce.DATAPOINTS["representatives"], {}, "percent", workforce.totals(in_eea).representatives)
        if outside:  # S1-7 paragraph 24 (c)
            put(workforce.DATAPOINTS["bargaining_outside_eea"], {}, "percent", workforce.totals(outside).bargaining)
    conditions = wc.entities(request, entities, rows, period)
    if conditions:
        workers = []
        for r in conditions:
            workers += [w for w in r.workers if w not in workers]
        for metric, ud, unit, amount in conditions_values(wc.totals(conditions), workers):
            put(wc.DATAPOINTS[metric], ud, unit, amount)
    conduct = bc.entities(request, entities, period)
    if conduct:
        for metric, ud, unit, amount in conduct_values(bc.totals(conduct)):
            put(bc.DATAPOINTS[metric], ud, unit, amount)
    wastes = waste.entities(request, entities)
    if wastes:
        for g, ud, amount in waste_shares(waste.totals(wastes)):
            put(waste.DATAPOINTS[g], ud, "percent", amount)
    return out
