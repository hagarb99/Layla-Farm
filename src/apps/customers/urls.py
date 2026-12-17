from django.urls import path

from . import views

app_name = "customers"

urlpatterns = [
    path("", views.account_home, name="account_home"),
    path("profile/", views.account_profile, name="profile"),
    path("orders/", views.account_orders, name="order_list"),
    path("orders/<str:order_number>/", views.account_order_detail, name="order_detail"),
    path("register/", views.customer_register, name="register"),
    path("login/", views.customer_login, name="login"),
    path("logout/", views.customer_logout, name="logout"),
    path("password-reset/", views.CustomerPasswordResetView.as_view(), name="password_reset"),
    path("password-reset/done/", views.CustomerPasswordResetDoneView.as_view(), name="password_reset_done"),
    path(
        "password-reset/<uidb64>/<token>/",
        views.CustomerPasswordResetConfirmView.as_view(),
        name="password_reset_confirm",
    ),
    path(
        "password-reset/complete/",
        views.CustomerPasswordResetCompleteView.as_view(),
        name="password_reset_complete",
    ),
]
