from django.urls import path

from . import views

app_name = "calculations"

urlpatterns = [
    path("group/<int:group_id>/", views.overview, name="overview"),
    path("group/<int:group_id>/run/", views.start, name="start"),
    path("entity/<int:entity_id>/", views.entity_results, name="entity"),
    path("group/<int:group_id>/water/", views.water_group, name="water_group"),
    path("entity/<int:entity_id>/water/", views.water_entity, name="water_entity"),
    path("group/<int:group_id>/waste/", views.waste_group, name="waste_group"),
    path("entity/<int:entity_id>/waste/", views.waste_entity, name="waste_entity"),
    path("group/<int:group_id>/key-materials/", views.materials_group, name="materials_group"),
    path("group/<int:group_id>/pollution/", views.pollution_group, name="pollution_group"),
    path("entity/<int:entity_id>/pollution/", views.pollution_entity, name="pollution_entity"),
    path("entity/<int:entity_id>/key-materials/", views.materials_entity, name="materials_entity"),
    path("group/<int:group_id>/workforce/", views.workforce_group, name="workforce_group"),
    path("entity/<int:entity_id>/workforce/", views.workforce_entity, name="workforce_entity"),
    path("group/<int:group_id>/business-conduct/", views.conduct_group, name="conduct_group"),
    path("entity/<int:entity_id>/business-conduct/", views.conduct_entity, name="conduct_entity"),
]
