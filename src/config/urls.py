"""
Root URL configuration for Layla Farm.
"""
from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("i18n/", include("django.conf.urls.i18n")),
]

urlpatterns += i18n_patterns(
    path("django-admin/", admin.site.urls),
    path("", include("apps.core.urls")),
    path("account/", include("apps.customers.urls")),
    path("shop/", include("apps.catalog.urls")),
    path("", include("apps.orders.urls")),
    path("dashboard/", include("apps.dashboard.urls")),
)

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
