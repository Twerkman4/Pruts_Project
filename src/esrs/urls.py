from django.urls import path

from . import views

app_name = "esrs"

urlpatterns = [
    path("<int:group_id>/", views.overview, name="overview"),
    path("<int:group_id>/topic/<str:code>/", views.topic, name="topic"),
    path("<int:group_id>/topic/<str:code>/answers/", views.answers, name="answers"),
    path("<int:group_id>/phase-in/", views.phase_in, name="phase_in"),
    path("<int:group_id>/topic/<str:code>/phase-in/", views.phase_in_topic, name="phase_in_topic"),
]
