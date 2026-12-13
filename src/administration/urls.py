from django.urls import path

from . import views

app_name = "administration"

urlpatterns = [
    path("<int:group_id>/", views.home, name="home"),
    path("<int:group_id>/group-settings/", views.group_settings, name="group_settings"),
    path("<int:group_id>/dimensions/", views.dimensions, name="dimensions"),
    path("<int:group_id>/roles/", views.roles, name="roles"),
    path("<int:group_id>/question-catalogue/", views.catalogue, name="catalogue"),
    path("<int:group_id>/question-catalogue/<str:version>/", views.catalogue_version, name="catalogue_version"),
    path("<int:group_id>/datapoints/", views.datapoints, name="datapoints"),
    path("<int:group_id>/group-lists/", views.lists, name="lists"),
]
