"""The administration area (SPEC 8, step 40): a start page and the read-only overviews. Rights come from access.policy."""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from access.policy import Action, decide, require
from accounts.models import Role
from core.saving import after_save
from core.texts import t
from datarequests.models import QuestionCatalogue
from esrs.catalogue import load
from facts.dimensions import FIXED, MEMBERS, OPEN_MEMBERS, SCENARIO_ACTUAL, USER_DEFINED
from tenancy import services as tenancy_services
from tenancy.forms import GroupSettingsForm
from tenancy.models import ReportingGroup

from .structure import blocks_for, group_lists, may_open

# What each role may do (SPEC section 4), in the order of that table. Texts: admin.roles.<role>.
ROLE_ORDER = [Role.GROUP_ADMIN, Role.GROUP_REVIEWER, Role.SUBHOLDING_MANAGER, Role.ENTITY_MANAGER, Role.ENTITY_USER, Role.AUDITOR]
GROUP_LEVEL = {Role.GROUP_ADMIN, Role.GROUP_REVIEWER, Role.AUDITOR}


def _group(request, group_id, action=Action.MANAGE_USERS):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, action, group)
    return group


def home(request, group_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    if not may_open(request.user, group):
        require(request.user, Action.MANAGE_USERS, group)  # refuses with the reason of the policy
    return render(request, "administration/home.html", {"group": group, "blocks": blocks_for(request.user, group)})


def group_settings(request, group_id):
    group = _group(request, group_id)
    decision = decide(request.user, Action.MANAGE_GROUP_SETTINGS, group)
    form = GroupSettingsForm(data=request.POST or None, instance=ReportingGroup.objects.get(pk=group.pk))
    if request.method == "POST":
        require(request.user, Action.MANAGE_GROUP_SETTINGS, group)
        if form.is_valid():
            try:
                tenancy_services.update_group_settings(request.user, group, **form.cleaned_data)
                messages.success(request, t("group_settings.saved"))
                return after_save(request, reverse("administration:group_settings", args=[group.id]), reverse("administration:home", args=[group.id]))
            except ValidationError as exc:
                for field, errors in exc.message_dict.items():
                    for error in errors:
                        form.add_error(field if field in form.fields else None, error)
    if not decision:
        for field in form.fields.values():
            field.disabled = True
    return render(request, "administration/group_settings.html",
                  {"group": group, "form": form, "can_edit": bool(decision), "locked_reason": decision.reason})


def dimensions(request, group_id):
    group = _group(request, group_id, Action.MANAGE_ENTITIES)
    user_defined = [{"key": key, "members": sorted(MEMBERS[key]), "from_list": key in OPEN_MEMBERS} for key in USER_DEFINED]
    return render(request, "administration/dimensions.html",
                  {"group": group, "fixed": FIXED, "scenario": SCENARIO_ACTUAL, "user_defined": user_defined})


def roles(request, group_id):
    group = _group(request, group_id)
    rows = [{"role": role, "level": "group" if role in GROUP_LEVEL else "unit" if role == Role.SUBHOLDING_MANAGER else "entity"}
            for role in ROLE_ORDER]
    return render(request, "administration/roles.html", {"group": group, "rows": rows})


def catalogue(request, group_id):
    group = _group(request, group_id)
    catalogues = QuestionCatalogue.objects.annotate(count=Count("questions")).order_by("-released_at", "-id")
    return render(request, "administration/catalogue.html", {"group": group, "catalogues": catalogues})


def catalogue_version(request, group_id, version):
    group = _group(request, group_id)
    item = get_object_or_404(QuestionCatalogue, version=version)
    return render(request, "administration/catalogue_version.html",
                  {"group": group, "catalogue": item, "questions": item.questions.order_by("order")})


def datapoints(request, group_id):
    group = _group(request, group_id)
    data = load()
    topics = data.topics
    code = request.GET.get("topic") or topics[0]["code"]
    topic = next((x for x in topics if x["code"] == code), None)
    if topic is None:
        raise Http404
    rows = [d for d in data.datapoints if d["topic"] == code]
    return render(request, "administration/datapoints.html", {
        "group": group, "topics": topics, "topic": topic, "rows": rows,
        "source": data.data["name"], "esrs_version": data.data["esrs_version"], "sha256": data.sha256})


def lists(request, group_id):
    group = _group(request, group_id)
    return render(request, "administration/lists.html", {"group": group, "lists": group_lists(group)})
