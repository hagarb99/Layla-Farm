from django.urls import path

from apps.customers.dashboard_views import (
    customer_detail,
    customer_list,
    customer_toggle_active,
)

from . import cms_views, views

app_name = "dashboard"

urlpatterns = [
    path("login/", views.dashboard_login, name="login"),
    path("logout/", views.dashboard_logout, name="logout"),
    path("", views.overview, name="overview"),
    path("products/", views.product_list, name="product_list"),
    path("products/create/", views.product_create, name="product_create"),
    path("products/<int:pk>/edit/", views.product_edit, name="product_edit"),
    path("products/<int:pk>/delete/", views.product_delete, name="product_delete"),
    path("categories/", views.category_list, name="category_list"),
    path("categories/create/", views.category_create, name="category_create"),
    path("categories/<int:pk>/edit/", views.category_edit, name="category_edit"),
    path("categories/<int:pk>/delete/", views.category_delete, name="category_delete"),
    path("units/", views.unit_list, name="unit_list"),
    path("units/create/", views.unit_create, name="unit_create"),
    path("units/<int:pk>/edit/", views.unit_edit, name="unit_edit"),
    path("units/<int:pk>/delete/", views.unit_delete, name="unit_delete"),
    path("orders/", views.order_list, name="order_list"),
    path("orders/<int:pk>/", views.order_detail, name="order_detail"),
    path("customers/", customer_list, name="customer_list"),
    path("customers/<int:pk>/", customer_detail, name="customer_detail"),
    path("customers/<int:pk>/toggle-active/", customer_toggle_active, name="customer_toggle_active"),
    path("reports/", views.store_reports, name="store_reports"),
    path("reports/export/", views.store_reports_export, name="store_reports_export"),
    path("cms/settings/", cms_views.cms_site_settings, name="cms_site_settings"),
    path("cms/pages/", cms_views.cms_page_list, name="cms_page_list"),
    path("cms/pages/create/", cms_views.cms_page_create, name="cms_page_create"),
    path("cms/pages/<int:pk>/edit/", cms_views.cms_page_edit, name="cms_page_edit"),
    path("cms/pages/<int:pk>/sections/", cms_views.cms_page_sections, name="cms_page_sections"),
    path("cms/pages/<int:page_pk>/sections/create/", cms_views.cms_section_create, name="cms_section_create"),
    path("cms/sections/<int:pk>/edit/", cms_views.cms_section_edit, name="cms_section_edit"),
    path("cms/sections/<int:pk>/delete/", cms_views.cms_section_delete, name="cms_section_delete"),
    path("cms/sections/<int:section_pk>/items/create/", cms_views.cms_item_create, name="cms_item_create"),
    path("cms/items/<int:pk>/edit/", cms_views.cms_item_edit, name="cms_item_edit"),
    path("cms/items/<int:pk>/delete/", cms_views.cms_item_delete, name="cms_item_delete"),
    path("team/", views.team_list, name="team_list"),
    path("team/create/", views.team_create, name="team_create"),
    path("team/<int:pk>/edit/", views.team_edit, name="team_edit"),
    path("team/<int:pk>/toggle-active/", views.team_toggle_active, name="team_toggle_active"),
]
