from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("logout-all/", views.logout_all_view, name="logout_all"),
    path("menu/entities/", views.toggle_entities_view, name="toggle_entities"),
    path("number-format/", views.number_format_view, name="number_format"),
    path("password/change/", views.password_change_view, name="password_change"),
    path("settings/", views.settings_view, name="settings"),
    path("settings/recovery-codes/", views.recovery_codes_view, name="recovery_codes"),
    path("tour/", views.tour_view, name="tour"),
    path("tour/done/", views.tour_done_view, name="tour_done"),
    path("two-factor/setup/", views.two_factor_setup_view, name="two_factor_setup"),
    path("two-factor/verify/", views.two_factor_verify_view, name="two_factor_verify"),
]
