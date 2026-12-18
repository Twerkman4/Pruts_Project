from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("context/period/", views.select_period, name="select_period"),
    path("context/pov/", views.select_pov, name="select_pov"),
    path("nodes/units/<int:unit_id>/", views.unit_overview, name="unit_overview"),
]
