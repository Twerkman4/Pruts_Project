from django.urls import path

from . import views

app_name = "submissions"

urlpatterns = [
    path("<int:entity_id>/", views.entity_detail, name="entity_detail"),
    path("<int:entity_id>/submit/<str:theme>/", views.submit, name="submit"),
    path("<int:entity_id>/reopen/<str:theme>/", views.reopen, name="reopen"),
]
