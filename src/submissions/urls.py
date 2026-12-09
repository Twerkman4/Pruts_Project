from django.urls import path

from . import views

app_name = "submissions"

urlpatterns = [
    path("<int:entity_id>/", views.entity_detail, name="entity_detail"),
    path("<int:entity_id>/note/", views.note_save, name="note_save"),
    path("<int:entity_id>/submit/", views.submit, name="submit"),
    path("<int:entity_id>/reopen/", views.reopen, name="reopen"),
]
