from typing import Any

from django.contrib.auth import password_validation
from rest_framework import serializers

from apps.administration.models import Department

from . import validators
from .models import User


class RegisterSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=50, validators=[validators.validate_full_name])
    email = serializers.EmailField(max_length=100, validators=[validators.validate_campus_email])
    student_id = serializers.CharField(max_length=12, validators=[validators.validate_student_id])
    phone = serializers.CharField(
        max_length=11, required=False, allow_blank=True, validators=[validators.validate_phone]
    )
    department = serializers.PrimaryKeyRelatedField(
        queryset=Department.objects.filter(is_active=True)
    )
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_email(self, value: str) -> str:
        value = value.lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value

    def validate_student_id(self, value: str) -> str:
        value = value.upper()
        if User.objects.filter(student_id=value).exists():
            raise serializers.ValidationError("This student ID is already registered.")
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        probe = User(email=attrs.get("email", ""), full_name=attrs.get("full_name", ""))
        try:
            password_validation.validate_password(attrs["password"], probe)
        except Exception as err:
            raise serializers.ValidationError(
                {"password": list(getattr(err, "messages", [str(err)]))}
            ) from err
        return attrs


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(trim_whitespace=False)


class UserSerializer(serializers.ModelSerializer):
    department = serializers.StringRelatedField()

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "role",
            "department",
            "student_id",
            "staff_id",
            "phone",
            "email_verified_at",
            "date_joined",
        ]
        read_only_fields = [
            "id",
            "email",
            "role",
            "department",
            "student_id",
            "staff_id",
            "email_verified_at",
            "date_joined",
        ]


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(trim_whitespace=False)
    new_password = serializers.CharField(trim_whitespace=False)
