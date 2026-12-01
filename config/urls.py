from django.urls import include, path


urlpatterns = [
    path("", include("marketplace.urls")),
    path("", include("accounts.urls")),
]

handler404 = "config.views.custom_404"
handler500 = "config.views.custom_500"
