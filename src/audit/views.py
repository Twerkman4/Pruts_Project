from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render

from access.policy import Action, require
from tenancy.models import ReportingGroup

from .models import AuditLogEntry
from .services import verify_chain


def audit_log(request, group_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.VIEW_AUDIT_LOG, group)
    entries = AuditLogEntry.objects.filter(tenant=group.tenant).order_by("-id")
    page = Paginator(entries, 50).get_page(request.GET.get("page"))
    return render(request, "audit/audit_log.html", {"group": group, "page": page, "chain": verify_chain()})
