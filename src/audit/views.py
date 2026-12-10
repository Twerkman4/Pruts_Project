from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils.text import slugify

from access.policy import Action, require
from tenancy.models import ReportingGroup

from . import export
from .models import AuditAction, AuditLogEntry
from .services import record, verify_chain


def audit_log(request, group_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.VIEW_AUDIT_LOG, group)
    entries = AuditLogEntry.objects.filter(tenant=group.tenant).order_by("-id")
    page = Paginator(entries, 50).get_page(request.GET.get("page"))
    return render(request, "audit/audit_log.html", {"group": group, "page": page, "chain": verify_chain()})


def audit_export(request, group_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.VIEW_AUDIT_LOG, group)
    entries = list(AuditLogEntry.objects.filter(tenant=group.tenant).order_by("id"))
    record(AuditAction.EXPORT, actor=request.user, obj=group, new={"export": "audit_log", "rows": len(entries)})
    response = HttpResponse(export.to_csv(entries), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{slugify(group.name)}-audit-log.csv"'
    return response
