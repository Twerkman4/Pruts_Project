from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils.text import slugify

from core.numbers import format_number
from core.texts import t

from access.policy import Action, current_period, require
from audit.models import AuditAction
from audit.services import record
from tenancy.models import Entity, ReportingGroup

from . import export, services


def _response(request, facts, name, obj):
    record(AuditAction.EXPORT, actor=request.user, obj=obj, new={"export": "facts", "rows": len(facts)})
    response = HttpResponse(export.to_csv(facts), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{slugify(name)}-facts.csv"'
    return response


def group_export(request, group_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.VIEW_GROUP, group)  # first, also when no period is open (security audit F1)
    period = current_period(group)
    facts = services.facts(request.user, group, period) if period else []
    return _response(request, facts, f"{group.name} {period.name if period else ''}", group)


def entity_export(request, entity_id):
    entity = get_object_or_404(Entity.objects.select_related("group"), pk=entity_id)
    require(request.user, Action.VIEW_ENTITY_DATA, entity)  # first, also when no period is open (security audit F1)
    period = current_period(entity.group)
    facts = services.facts(request.user, entity.group, period, entity=entity) if period else []
    return _response(request, facts, f"{entity.name} {period.name if period else ''}", entity)


# Excel (step 38) ------------------------------------------------------------------------------------

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _xlsx_response(request, content, name, obj, rows):
    record(AuditAction.EXPORT, actor=request.user, obj=obj, new={"export": "facts_xlsx", "rows": rows,
                                                                 "theme": request.GET.get("theme", "")})
    response = HttpResponse(content, content_type=XLSX)
    response["Content-Disposition"] = f'attachment; filename="{slugify(name)}-facts.xlsx"'
    return response


def group_export_xlsx(request, group_id):
    """All facts of the group, a wide sheet per theme with subtotals, and the data quality. Filters: ?theme=E3 and
    ?unit=<sub-consolidation id> (that unit and everything under it)."""
    from datarequests.services import request_for
    from review import quality
    from tenancy.structure import entity_ids_in_units

    from . import xlsx

    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.VIEW_GROUP, group)  # first, also when no period is open (security audit F1)
    period = current_period(group)
    facts = services.facts(request.user, group, period) if period else []
    entities = list(group.entities.filter(is_active=True).select_related("unit").order_by("name"))
    unit = request.GET.get("unit", "")
    if unit.isdigit():
        ids = entity_ids_in_units(group, [int(unit)])
        entities = [e for e in entities if e.id in ids]
        names = {e.name for e in entities}
        facts = [f for f in facts if f.entity in names]
    data_request = request_for(period)
    quality_rows = quality.answers_by_entity(data_request, entities) if data_request else []
    rows = xlsx.tree_rows(group, entities)
    theme = request.GET.get("theme") or None
    run = services._run(group, period) if period and theme in (None, "E1") else None
    account_sheet = None
    if run is not None:  # GHG accounts per node of the entity tree (step 46)
        ids = {e.name: e.id for e in entities}
        columns = [(label, {ids[n] for n in (members if members is not None else [own]) if n in ids})
                   for label, _, members, own in rows]
        emissions = list(run.emissions.select_related("spend_line__spend_category"))
        account_sheet = (run, [r for r in emissions if r.entity_id in set(ids.values())], columns)
    hierarchy_blocks = _hierarchy_blocks(group, period, facts, entities, rows, theme) if period else []
    content = xlsx.build(facts, rows, theme=theme, quality_rows=quality_rows, accounts=account_sheet,
                         hierarchy=hierarchy_blocks)
    return _xlsx_response(request, content, f"{group.name} {period.name if period else ''}", group, len(facts))


def entity_export_xlsx(request, entity_id):
    """The facts of one entity: the facts sheet and a wide sheet per theme (no other entities, no group rows)."""
    from . import xlsx

    entity = get_object_or_404(Entity.objects.select_related("group"), pk=entity_id)
    require(request.user, Action.VIEW_ENTITY_DATA, entity)  # first, also when no period is open (security audit F1)
    period = current_period(entity.group)
    facts = services.facts(request.user, entity.group, period, entity=entity) if period else []
    content = xlsx.build(facts, [(entity.name, 0, None, entity.name)], theme=request.GET.get("theme") or None)
    return _xlsx_response(request, content, f"{entity.name} {period.name if period else ''}", entity, len(facts))


# Compare with the previous period (SPEC 5.11, step 42) ---------------------------------------------------------------

def _comparison(request, group_id):
    """The comparison of the current period for the scope and theme in the query: ?scope=u<unit id> or e<entity id>
    (empty: the whole group) and ?theme=E1. Group roles only (checked in compare)."""
    from tenancy.structure import entity_ids_in_units, tree

    from . import compare

    group = get_object_or_404(ReportingGroup, pk=group_id)
    period = current_period(group)
    scope = request.GET.get("scope", "")
    entities = list(group.entities.select_related("unit").order_by("name"))
    names = None
    if scope[:1] == "u" and scope[1:].isdigit():
        ids = entity_ids_in_units(group, [int(scope[1:])])
        names = {e.name for e in entities if e.id in ids}
    elif scope[:1] == "e" and scope[1:].isdigit():
        names = {e.name for e in entities if e.id == int(scope[1:])}
    else:
        scope = ""
    if period is None:
        from access.policy import Action, require

        require(request.user, Action.VIEW_GROUP, group)
        return group, None, None, [], scope, "", tree(group)
    result = compare.compare(request.user, group, period, names)
    themes = result.themes()
    theme = request.GET.get("theme", "")
    if theme not in themes:
        theme = themes[0] if themes else ""
    rows = [r for r in result.rows if r.theme == theme]
    return group, period, result, rows, scope, theme, tree(group)


def compare_page(request, group_id):
    group, period, result, rows, scope, theme, tree_rows = _comparison(request, group_id)
    scopes = [(f"u{r['unit'].id}" if "unit" in r else f"e{r['entity'].id}", r["unit"].cons_name if "unit" in r else r["entity"].name, r["depth"] + 1)
              for r in tree_rows]
    return render(request, "facts/compare.html", {"group": group, "period": period, "result": result, "rows": rows,
                                                  "scope": scope, "theme": theme, "scopes": scopes})


def compare_export(request, group_id):
    from . import compare

    group, period, result, rows, scope, theme, _ = _comparison(request, group_id)
    content = compare.to_csv(result, rows) if result else ""
    record(AuditAction.EXPORT, actor=request.user, obj=group,
           new={"export": "compare", "rows": len(rows), "theme": theme, "scope": scope})
    response = HttpResponse(content, content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{slugify(f"{group.name} {period.name if period else ""} compare {theme}")}.csv"'
    return response


# Draft sustainability statement in Word (step 44) ---------------------------------------------------------------

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def statement_docx(request, group_id):
    """The draft sustainability statement of the current period. Group roles only (checked in the statement)."""
    from . import statement

    group = get_object_or_404(ReportingGroup, pk=group_id)
    period = current_period(group)
    if period is None:
        from access.policy import Action, require
        from django.http import Http404

        require(request.user, Action.VIEW_GROUP, group)
        raise Http404
    content = statement.build(request.user, group, period)
    record(AuditAction.EXPORT, actor=request.user, obj=group, new={"export": "statement_docx", "period": period.name})
    response = HttpResponse(content, content_type=DOCX)
    response["Content-Disposition"] = f'attachment; filename="{slugify(f"{group.name} {period.name}")}-sustainability-statement.docx"'
    return response


# Account and dimension trees (step 47) -------------------------------------------------------------------------------


def accounts_page(request, group_id):
    """Accounts and dimensions like OneStream for one topic and one node of the entity tree: ?theme=E1 and ?scope=
    ('' the group (cons), u<id> a sub-consolidation (cons), e<id> one entity). Group roles only (checked in facts)."""
    from tenancy.structure import entity_ids_in_units, tree

    from . import hierarchy
    from .compare import _in_scope

    group = get_object_or_404(ReportingGroup, pk=group_id)
    period = current_period(group)
    if period is None:
        from access.policy import Action, require

        require(request.user, Action.VIEW_GROUP, group)
        return render(request, "facts/accounts.html", {"group": group, "period": None})
    facts = services.facts(request.user, group, period)
    choices = [("", group.cons_name, 0)]
    for r in tree(group):
        choices.append((f"u{r['unit'].id}", r["unit"].cons_name, r["depth"] + 1) if "unit" in r
                       else (f"e{r['entity'].id}", r["entity"].name, r["depth"] + 1))
    scope = request.GET.get("scope", "")
    if scope not in {c[0] for c in choices}:
        scope = ""
    names = None
    if scope.startswith("u"):
        ids = entity_ids_in_units(group, [int(scope[1:])])
        names = set(group.entities.filter(id__in=ids).values_list("name", flat=True))
    elif scope.startswith("e"):
        names = set(group.entities.filter(id=int(scope[1:])).values_list("name", flat=True))
    facts = _in_scope(facts, group, names)
    themes = hierarchy.topics_with_numbers(facts)
    theme = request.GET.get("theme", "")
    if theme not in themes:
        theme = themes[0] if themes else ""
    rows = []
    if theme:
        entities = list(group.entities.filter(name__in=names) if names is not None else group.entities.all())
        rows = _node_rows(facts, theme, period, entities)
    return render(request, "facts/accounts.html", {
        "group": group, "period": period, "themes": themes, "theme": theme, "scope": scope, "choices": choices,
        "rows": [{"r": r, **_account_columns(r)} for r in rows]})


def _node_rows(facts, theme, period, entities, rates=None):
    """The account tree of one topic for one node: the same code for the page and the Excel export (step 48 and 49)."""
    from calculations.working_conditions import rates_for

    from . import hierarchy
    from .consolidation import node_ratios

    return hierarchy.build(facts, theme, rates=rates if rates is not None else rates_for(period),
                           ratios=node_ratios(period, entities))


def _hierarchy_blocks(group, period, facts, entities, rows, theme):
    """Accounts and dimensions per node of the entity tree for the Excel export (step 49, SPEC 5.7): [(node, depth,
    [(topic, rows)])]. rows: the tree rows of the wide sheets (xlsx.tree_rows). The facts are the ones the user may see."""
    from calculations.working_conditions import rates_for

    from . import hierarchy
    from .compare import _in_scope

    rates = rates_for(period)
    blocks = []
    for label, depth, members, own in rows:
        if depth == 0 and own == group.name:  # the group (cons): every fact, the group's own answers included
            node_facts, node_entities = facts, entities
        else:
            names = set(members) if members is not None else {own}
            node_facts = _in_scope(facts, group, names)
            node_entities = [e for e in entities if e.name in names]
        themes = [th for th in hierarchy.topics_with_numbers(node_facts) if theme in (None, th)]
        topics = [(th, _node_rows(node_facts, th, period, node_entities, rates)) for th in themes]
        if topics:
            blocks.append((label, depth, topics))
    return blocks


def _account_columns(row):
    """The five consolidation columns of one row of the account tree, as text (SPEC 5.1, step 48)."""
    if row.kind == "requirement":
        return {"columns": []}
    v = row.value
    if v is None:
        return {"columns": ["–", "", "", "", "–"]}

    def fmt(amount):
        return "–" if amount is None else format_number(amount)

    local = fmt(v.local)
    if v.local is not None and v.local_unit and v.local_unit != row.unit:
        local = f"{local} {v.local_unit}"
    if not v.consolidates:
        return {"columns": [local, "", "", "", t("hierarchy.not_consolidated")]}
    if v.ratio:
        return {"columns": [local, "", "", "", fmt(v.consolidated)]}
    translated = t("hierarchy.no_rate") if v.translated is None and v.local is not None else fmt(v.translated)
    return {"columns": [local, translated, fmt(v.share), fmt(v.elimination), fmt(v.consolidated)]}
