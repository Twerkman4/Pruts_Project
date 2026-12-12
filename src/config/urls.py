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
    path("scope3/", include("scope3.urls")),
    path("review/", include("review.urls")),
    path("disclosures/", include("disclosures.urls")),  # group disclosures per topic (E1 to E5)
    path("esrs/", include("esrs.urls")),
    path("facts/", include("facts.urls")),
    path("administration/", include("administration.urls")),
]

handler403 = "core.views.permission_denied"
