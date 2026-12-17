from django.urls import path

from .views import health_check, privacy_policy, setup_home

app_name = "core"

urlpatterns = [
    path("", setup_home, name="home"),
    path("health/", health_check, name="health"),
    path("privacy/", privacy_policy, name="privacy"),
]
