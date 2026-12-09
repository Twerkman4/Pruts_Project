from django.urls import path

from . import views

app_name = "calculations"

urlpatterns = [
    path("group/<int:group_id>/", views.overview, name="overview"),
    path("group/<int:group_id>/run/", views.start, name="start"),
    path("entity/<int:entity_id>/", views.entity_results, name="entity"),
]
