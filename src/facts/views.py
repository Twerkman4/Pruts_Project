from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils.text import slugify

from access.policy import current_period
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
    period = current_period(group)
    facts = services.facts(request.user, group, period) if period else []
    return _response(request, facts, f"{group.name} {period.name if period else ''}", group)


def entity_export(request, entity_id):
    entity = get_object_or_404(Entity.objects.select_related("group"), pk=entity_id)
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
    period = current_period(group)
    facts = services.facts(request.user, group, period) if period else []  # checks the rights
    entities = list(group.entities.filter(is_active=True).select_related("unit").order_by("name"))
    unit = request.GET.get("unit", "")
    if unit.isdigit():
        ids = entity_ids_in_units(group, [int(unit)])
        entities = [e for e in entities if e.id in ids]
        names = {e.name for e in entities}
        facts = [f for f in facts if f.entity in names]
    data_request = request_for(period)
    quality_rows = quality.answers_by_entity(data_request, entities) if data_request else []
    content = xlsx.build(facts, xlsx.tree_rows(group, entities), theme=request.GET.get("theme") or None,
                         quality_rows=quality_rows)
    return _xlsx_response(request, content, f"{group.name} {period.name if period else ''}", group, len(facts))


def entity_export_xlsx(request, entity_id):
    """The facts of one entity: the facts sheet and a wide sheet per theme (no other entities, no group rows)."""
    from . import xlsx

    entity = get_object_or_404(Entity.objects.select_related("group"), pk=entity_id)
    period = current_period(entity.group)
    facts = services.facts(request.user, entity.group, period, entity=entity) if period else []  # checks the rights
    content = xlsx.build(facts, [(entity.name, 0, None)], theme=request.GET.get("theme") or None)
    return _xlsx_response(request, content, f"{entity.name} {period.name if period else ''}", entity, len(facts))
