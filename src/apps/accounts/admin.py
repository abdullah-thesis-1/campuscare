from typing import Any

from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import ReadOnlyPasswordHashField

from .models import User


class UserCreateForm(forms.ModelForm):
    password1 = forms.CharField(label="Password", widget=forms.PasswordInput)
    password2 = forms.CharField(label="Confirm password", widget=forms.PasswordInput)

    class Meta:
        model = User
        fields = ("email", "full_name", "role", "department", "student_id", "staff_id")

    def clean_password2(self) -> str:
        p1, p2 = self.cleaned_data.get("password1"), self.cleaned_data.get("password2")
        if p1 and p2 and p1 != p2:
            raise forms.ValidationError("Passwords don't match.")
        return p2 or ""

    def save(self, commit: bool = True) -> Any:
        user = super().save(commit=False)
        user.email = user.email.lower()
        user.set_password(self.cleaned_data["password1"])
        if commit:
            user.save()
        return user


class UserEditForm(forms.ModelForm):
    password = ReadOnlyPasswordHashField(label="Password")

    class Meta:
        model = User
        fields = (
            "email",
            "password",
            "full_name",
            "role",
            "department",
            "student_id",
            "staff_id",
            "phone",
            "photo",
            "is_active",
            "email_verified_at",
            "locked_until",
            "deactivated_at",
            "is_staff",
            "is_superuser",
            "groups",
        )


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    form = UserEditForm
    add_form = UserCreateForm
    ordering = ("full_name",)
    list_display = (
        "full_name",
        "email",
        "role",
        "department",
        "is_active",
        "email_verified_at",
        "locked_until",
    )
    list_filter = ("role", "is_active", "department")
    search_fields = ("full_name", "email", "student_id", "staff_id")
    readonly_fields = ("date_joined", "last_login", "failed_login_count")
    filter_horizontal = ("groups",)
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        (
            "Profile",
            {
                "fields": (
                    "full_name",
                    "role",
                    "department",
                    "student_id",
                    "staff_id",
                    "phone",
                    "photo",
                )
            },
        ),
        (
            "Status",
            {
                "fields": (
                    "is_active",
                    "email_verified_at",
                    "locked_until",
                    "failed_login_count",
                    "deactivated_at",
                    "last_login",
                    "date_joined",
                )
            },
        ),
        ("Django admin access", {"fields": ("is_staff", "is_superuser", "groups")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "full_name",
                    "role",
                    "department",
                    "student_id",
                    "staff_id",
                    "password1",
                    "password2",
                ),
            },
        ),
    )
