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
