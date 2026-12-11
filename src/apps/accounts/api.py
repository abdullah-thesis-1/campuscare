"""Accounts REST API (/api/v1/auth/). Errors use the standard error body."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.decorators import method_decorator
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.exceptions import DomainError, error_body

from . import services
from .serializers import (
    ChangePasswordSerializer,
    LoginSerializer,
    RegisterSerializer,
    UserSerializer,
)


class RegisterAPI(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "register"

    @extend_schema(request=RegisterSerializer, responses={201: UserSerializer})
    def post(self, request: Request) -> Response:
        s = RegisterSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = services.register_student(**s.validated_data)
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


@method_decorator(transaction.non_atomic_requests, name="dispatch")
class LoginAPI(APIView):
    """Returns access + refresh JWT. Not atomic so failed attempts are counted (lockout)."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @extend_schema(request=LoginSerializer)
    def post(self, request: Request) -> Response:
        s = LoginSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            user = services.authenticate_user(
                s.validated_data["email"], s.validated_data["password"], request
            )
        except DomainError as err:  # returned, not raised, so nothing is rolled back
            return Response(error_body(err.code, err.message, err.details), status=err.http_status)
        refresh = RefreshToken.for_user(user)
        return Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "user": UserSerializer(user).data,
            }
        )


class LogoutAPI(APIView):
    def post(self, request: Request) -> Response:
        try:
            RefreshToken(request.data.get("refresh", "")).blacklist()
        except TokenError:
            return Response(
                error_body("TOKEN_INVALID", "Refresh token is invalid or expired."),
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeAPI(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "patch"]

    def get_object(self):  # type: ignore[no-untyped-def]
        return self.request.user


class ChangePasswordAPI(APIView):
    @extend_schema(request=ChangePasswordSerializer)
    def post(self, request: Request) -> Response:
        s = ChangePasswordSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            services.change_password(
                request.user,
                s.validated_data["current_password"],
                s.validated_data["new_password"],
                request,
            )
        except ValidationError as err:
            return Response(
                error_body(
                    "VALIDATION_ERROR",
                    "Please choose a different password.",
                    {"new_password": err.messages},
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class ForgotPasswordAPI(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "register"

    def post(self, request: Request) -> Response:
        services.request_password_reset(str(request.data.get("email", "")))
        return Response(
            {"detail": "If an account exists for that email, a reset link is on its way."}
        )
