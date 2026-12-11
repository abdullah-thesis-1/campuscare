from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from . import api

urlpatterns = [
    path("register/", api.RegisterAPI.as_view(), name="api-register"),
    path("login/", api.LoginAPI.as_view(), name="api-login"),
    path("refresh/", TokenRefreshView.as_view(), name="api-refresh"),
    path("logout/", api.LogoutAPI.as_view(), name="api-logout"),
    path("me/", api.MeAPI.as_view(), name="api-me"),
    path("password/change/", api.ChangePasswordAPI.as_view(), name="api-password-change"),
    path("password/forgot/", api.ForgotPasswordAPI.as_view(), name="api-password-forgot"),
]
