from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("context/period/", views.select_period, name="select_period"),
]
