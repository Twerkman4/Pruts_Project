from django.urls import path

from . import views

app_name = "audit"

urlpatterns = [
    path("<int:group_id>/", views.audit_log, name="audit_log"),
    path("<int:group_id>/export/", views.audit_export, name="audit_export"),
]
