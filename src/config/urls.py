from django.urls import include, path

urlpatterns = [
    path("", include("core.urls")),
    path("account/", include("accounts.urls")),
    path("groups/", include("tenancy.urls")),
    path("entities/", include("submissions.urls")),
    path("audit/", include("audit.urls")),
    path("dma/", include("materiality.urls")),
    path("data-request/", include("datarequests.urls")),
    path("emissions/", include("calculations.urls")),
]

handler403 = "core.views.permission_denied"
