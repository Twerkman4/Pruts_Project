from django.urls import path

from . import views

app_name = "facts"
urlpatterns = [
    path("group/<int:group_id>/export.csv", views.group_export, name="group_export"),
    path("entity/<int:entity_id>/export.csv", views.entity_export, name="entity_export"),
]
