from django.urls import path

from .views import product_detail, product_list

app_name = "catalog"

urlpatterns = [
    path("", product_list, name="product_list"),
    path("product/<slug:slug>/", product_detail, name="product_detail"),
]
