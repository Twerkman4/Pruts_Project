from django.urls import path

from . import views

app_name = "materiality"

# The pages of one DMA come twice: for the group and (step 85) for one sub-holding, under units/<unit_id>/.
_PERIOD_PAGES = [
    ("start", "start/", views.start),
    ("thresholds", "thresholds/", views.thresholds),
    ("entity_specific_add", "entity-specific/", views.entity_specific_add),
    ("evidence_add", "evidence/", views.evidence_add),
    ("result", "result/", views.result),
    ("result_xlsx", "result.xlsx", views.result_xlsx),
    ("result_docx", "result.docx", views.result_docx),
    ("approve", "approve/", views.approve),
    ("reopen", "reopen/", views.reopen),
]

urlpatterns = [path("<int:group_id>/", views.overview, name="overview")]
urlpatterns += [path(f"<int:group_id>/periods/<int:period_id>/{route}", view, name=name) for name, route, view in _PERIOD_PAGES]
urlpatterns += [path("<int:group_id>/units/<int:unit_id>/", views.unit_overview, name="overview_unit")]
urlpatterns += [
    path(f"<int:group_id>/units/<int:unit_id>/periods/<int:period_id>/{route}", view, name=f"{name}_unit")
    for name, route, view in _PERIOD_PAGES
]
urlpatterns += [path("<int:group_id>/entities/<int:entity_id>/", views.entity_overview, name="overview_entity")]
urlpatterns += [
    path(f"<int:group_id>/entities/<int:entity_id>/periods/<int:period_id>/{route}", view, name=f"{name}_entity")
    for name, route, view in _PERIOD_PAGES
]
urlpatterns += [
    path("<int:group_id>/items/<int:item_id>/", views.item_detail, name="item_detail"),
    path("<int:group_id>/items/<int:item_id>/scope/", views.item_scope, name="item_scope"),
    path("<int:group_id>/items/<int:item_id>/iros/", views.iro_add, name="iro_add"),
    path("<int:group_id>/iros/<int:iro_id>/delete/", views.iro_delete, name="iro_delete"),
    path("<int:group_id>/evidence/<int:attachment_id>/delete/", views.evidence_delete, name="evidence_delete"),
]
