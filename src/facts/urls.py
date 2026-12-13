from django.urls import path

from . import views

app_name = "facts"
urlpatterns = [
    path("group/<int:group_id>/export.csv", views.group_export, name="group_export"),
    path("entity/<int:entity_id>/export.csv", views.entity_export, name="entity_export"),
    path("group/<int:group_id>/export.xlsx", views.group_export_xlsx, name="group_export_xlsx"),
    path("entity/<int:entity_id>/export.xlsx", views.entity_export_xlsx, name="entity_export_xlsx"),
    path("group/<int:group_id>/compare/", views.compare_page, name="compare"),
    path("group/<int:group_id>/compare.csv", views.compare_export, name="compare_export"),
    path("group/<int:group_id>/accounts/", views.accounts_page, name="accounts"),
    path("group/<int:group_id>/sustainability-statement.docx", views.statement_docx, name="statement_docx"),
]
