from django.urls import path

from . import views

app_name = "disclosures"

P = "<int:group_id>/periods/<int:period_id>/"

urlpatterns = [
    path("<int:group_id>/", views.overview, name="overview"),
    path(P + "start/", views.start, name="start"),
    path(P + "switch/", views.switch, name="switch"),
    path(P + "phase-in/", views.phase_in, name="phase_in"),
    path(P + "approve/", views.approve, name="approve"),
    path(P + "reopen/", views.reopen, name="reopen"),
    path(P + "requirements/<str:code>/", views.narrative, name="narrative"),
    path(P + "target-values/<int:item_id>/", views.target, name="target"),
    path(P + "target-values/<int:item_id>/baseline/", views.baseline_from_approval, name="baseline_from_approval"),
    path(P + "values/<int:value_id>/delete/", views.value_delete, name="value_delete"),
    path(P + "<str:kind>/", views.item_list, name="items"),
    path(P + "<str:kind>/new/", views.item_edit, name="item_new"),
    path(P + "<str:kind>/no-items/", views.no_items, name="no_items"),
    path(P + "<str:kind>/<int:item_id>/", views.item_edit, name="item_edit"),
    path(P + "<str:kind>/<int:item_id>/delete/", views.item_delete, name="item_delete"),
]
