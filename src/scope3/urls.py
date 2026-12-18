from django.urls import path

from . import views

app_name = "scope3"

urlpatterns = [
    path("group/<int:group_id>/", views.overview, name="overview"),
    path("group/<int:group_id>/category/<int:number>/", views.category_status, name="category_status"),
    path("group/<int:group_id>/save/", views.group_save, name="group_save"),
    path("group/<int:group_id>/spend-categories/add/", views.spend_category_add, name="spend_category_add"),
    path("group/<int:group_id>/spend-categories/proposal/", views.load_proposal, name="load_proposal"),
    path("spend-category/<int:sc_id>/rename/", views.spend_category_rename, name="spend_category_rename"),
    path("spend-category/<int:sc_id>/toggle/", views.spend_category_toggle, name="spend_category_toggle"),
    path("spend-category/<int:sc_id>/description/", views.spend_category_description, name="spend_category_description"),
    path("entity/<int:entity_id>/", views.entity, name="entity"),
    path("entity/<int:entity_id>/line/", views.line_save, name="line_add"),
    path("entity/<int:entity_id>/line/<int:line_id>/", views.line_save, name="line_edit"),
    path("line/<int:line_id>/delete/", views.line_delete, name="line_delete"),
    path("entity/<int:entity_id>/submit/", views.submit, name="submit"),
    path("entity/<int:entity_id>/reopen/", views.reopen, name="reopen"),
]
