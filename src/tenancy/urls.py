from django.urls import path

from . import views

app_name = "tenancy"

urlpatterns = [
    path("<int:group_id>/entities/", views.entity_list, name="entity_list"),
    path("<int:group_id>/entities/<int:entity_id>/edit/", views.entity_edit, name="entity_edit"),
    path("<int:group_id>/structure/", views.structure, name="structure"),
    path("<int:group_id>/structure/move/", views.structure_move, name="structure_move"),
    path("<int:group_id>/structure/units/<int:unit_id>/", views.unit_edit, name="unit_edit"),
    path("<int:group_id>/users/", views.user_list, name="user_list"),
    path("<int:group_id>/users/<int:user_id>/", views.user_detail, name="user_detail"),
    path("<int:group_id>/users/<int:user_id>/reset-password/", views.user_reset_password, name="user_reset_password"),
    path("<int:group_id>/users/<int:user_id>/end-sessions/", views.user_end_sessions, name="user_end_sessions"),
    path("<int:group_id>/users/<int:user_id>/reset-two-factor/", views.user_reset_two_factor, name="user_reset_two_factor"),
    path("<int:group_id>/roles/<int:assignment_id>/remove/", views.role_remove, name="role_remove"),
    path("<int:group_id>/periods/", views.period_list, name="period_list"),
    path("<int:group_id>/periods/status/", views.period_status_all, name="period_status_all"),
    path("<int:group_id>/periods/<int:period_id>/status/", views.period_status, name="period_status"),
    path("<int:group_id>/periods/<int:period_id>/start-from-previous/", views.period_start_from_previous, name="period_start_from_previous"),
]
