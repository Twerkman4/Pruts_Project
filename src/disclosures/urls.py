from django.urls import path

from . import views

app_name = "disclosures"

P = "<int:group_id>/periods/<int:period_id>/"
T = "<int:group_id>/topics/<str:topic>/periods/<int:period_id>/"  # the same pages for E1 to E5 (step 22)

E1_URLS = [
    path("<int:group_id>/", views.overview, name="overview"),
    path(P + "start/", views.start, name="start"),
    path(P + "switch/", views.switch, name="switch"),
    path(P + "approve/", views.approve, name="approve"),
    path(P + "reopen/", views.reopen, name="reopen"),
    path(P + "requirements/<str:code>/", views.narrative, name="narrative"),
    path(P + "water-stress/", views.water_stress, name="water_stress"),
    path(P + "key-materials/", views.key_materials, name="key_materials"),
    path(P + "pollutants/", views.pollutant_list, name="pollutants"),
    path(P + "regions/", views.regions, name="regions"),
    path(P + "key-products/", views.key_products, name="key_products"),
    path(P + "biodiversity/", views.biodiversity, name="biodiversity"),
    path(P + "supplier-categories/", views.supplier_categories, name="supplier_categories"),
    path(P + "target-values/<int:item_id>/", views.target, name="target"),
    path(P + "target-values/<int:item_id>/baseline/", views.baseline_from_approval, name="baseline_from_approval"),
    path(P + "values/<int:value_id>/delete/", views.value_delete, name="value_delete"),
    path(P + "<str:kind>/", views.item_list, name="items"),
    path(P + "<str:kind>/new/", views.item_edit, name="item_new"),
    path(P + "<str:kind>/no-items/", views.no_items, name="no_items"),
    path(P + "<str:kind>/<int:item_id>/", views.item_edit, name="item_edit"),
    path(P + "<str:kind>/<int:item_id>/delete/", views.item_delete, name="item_delete"),
]

# Every page with a topic in the path, under the same names. Reverse picks the pattern by the arguments given.
TOPIC_URLS = [path("<int:group_id>/topics/<str:topic>/", views.overview, name="overview")] + [
    path(T + str(p.pattern).removeprefix(P), p.callback, name=p.name) for p in E1_URLS if str(p.pattern).startswith(P)
]
urlpatterns = E1_URLS + TOPIC_URLS
