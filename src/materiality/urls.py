from django.urls import path

from . import views

app_name = "materiality"

urlpatterns = [
    path("<int:group_id>/", views.overview, name="overview"),
    path("<int:group_id>/periods/<int:period_id>/start/", views.start, name="start"),
    path("<int:group_id>/periods/<int:period_id>/thresholds/", views.thresholds, name="thresholds"),
    path("<int:group_id>/periods/<int:period_id>/entity-specific/", views.entity_specific_add, name="entity_specific_add"),
    path("<int:group_id>/periods/<int:period_id>/evidence/", views.evidence_add, name="evidence_add"),
    path("<int:group_id>/periods/<int:period_id>/result/", views.result, name="result"),
    path("<int:group_id>/periods/<int:period_id>/result.xlsx", views.result_xlsx, name="result_xlsx"),
    path("<int:group_id>/periods/<int:period_id>/result.docx", views.result_docx, name="result_docx"),
    path("<int:group_id>/periods/<int:period_id>/approve/", views.approve, name="approve"),
    path("<int:group_id>/periods/<int:period_id>/reopen/", views.reopen, name="reopen"),
    path("<int:group_id>/items/<int:item_id>/", views.item_detail, name="item_detail"),
    path("<int:group_id>/items/<int:item_id>/scope/", views.item_scope, name="item_scope"),
    path("<int:group_id>/items/<int:item_id>/iros/", views.iro_add, name="iro_add"),
    path("<int:group_id>/iros/<int:iro_id>/delete/", views.iro_delete, name="iro_delete"),
    path("<int:group_id>/evidence/<int:attachment_id>/delete/", views.evidence_delete, name="evidence_delete"),
]
