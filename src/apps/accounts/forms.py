"""Server-side validated forms (constitution Art. 7.3). Rules come from validators.py and services."""

from typing import Any

from django import forms
from django.contrib.auth import password_validation

from apps.administration.models import Department

from . import validators
from .models import User

INPUT = {"class": "form-control form-control-lg"}


def _attrs(testid: str, **extra: Any) -> dict[str, Any]:
    return {**INPUT, "data-testid": testid, **extra}


class RegisterForm(forms.Form):
    full_name = forms.CharField(
        label="Full name",
        max_length=50,
        validators=[validators.validate_full_name],
        widget=forms.TextInput(attrs=_attrs("register-name-input", autocomplete="name")),
    )
    email = forms.EmailField(
        label="University email",
        max_length=100,
        validators=[validators.validate_campus_email],
        widget=forms.EmailInput(attrs=_attrs("register-email-input", autocomplete="email")),
    )
    student_id = forms.CharField(
        label="Student ID",
        max_length=12,
        validators=[validators.validate_student_id],
        widget=forms.TextInput(attrs=_attrs("register-studentid-input", placeholder="22BSCS-0456")),
    )
    phone = forms.CharField(
        label="Phone (optional)",
        required=False,
        max_length=11,
        validators=[validators.validate_phone],
        widget=forms.TextInput(attrs=_attrs("register-phone-input", placeholder="03001234567")),
    )
    department = forms.ModelChoiceField(
        label="Department",
        queryset=Department.objects.none(),
        widget=forms.Select(
            attrs={
                "class": "form-select form-select-lg",
                "data-testid": "register-department-select",
            }
        ),
    )
    password = forms.CharField(
        label="Password",
        strip=False,
        widget=forms.PasswordInput(
            attrs=_attrs("register-password-input", autocomplete="new-password")
        ),
    )
    password_confirm = forms.CharField(
        label="Confirm password",
        strip=False,
        widget=forms.PasswordInput(
            attrs=_attrs("register-confirm-password-input", autocomplete="new-password")
        ),
    )
    accept_terms = forms.BooleanField(
        label="I agree to the acceptable use policy and privacy notice.",
        widget=forms.CheckboxInput(
            attrs={"class": "form-check-input", "data-testid": "register-terms-checkbox"}
        ),
    )

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["department"].queryset = Department.objects.filter(
            is_active=True, handles_complaints=False
        )

    def clean_full_name(self) -> str:
        return self.cleaned_data["full_name"].strip()

    def clean_email(self) -> str:
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                "An account with this email already exists. Try logging in."
            )
        return email

    def clean_student_id(self) -> str:
        sid = self.cleaned_data["student_id"].strip().upper()
        if User.objects.filter(student_id=sid).exists():
            raise forms.ValidationError("This student ID is already registered.")
        return sid

    def clean(self) -> dict[str, Any]:
        data = super().clean()
        pw, pw2 = data.get("password"), data.get("password_confirm")
        if pw and pw2 and pw != pw2:
            self.add_error("password_confirm", "Passwords don't match.")
        if pw:
            probe = User(email=data.get("email", ""), full_name=data.get("full_name", ""))
            try:
                password_validation.validate_password(pw, probe)
            except forms.ValidationError as err:
                self.add_error("password", err)
        return data


class LoginForm(forms.Form):
    email = forms.EmailField(
        label="University email",
        widget=forms.EmailInput(
            attrs=_attrs("login-email-input", autocomplete="email", autofocus=True)
        ),
    )
    password = forms.CharField(
        label="Password",
        strip=False,
        widget=forms.PasswordInput(
            attrs=_attrs("login-password-input", autocomplete="current-password")
        ),
    )
    remember_me = forms.BooleanField(
        label="Keep me signed in for 14 days",
        required=False,
        widget=forms.CheckboxInput(
            attrs={"class": "form-check-input", "data-testid": "login-remember-checkbox"}
        ),
    )


class EmailOnlyForm(forms.Form):
    email = forms.EmailField(
        label="University email",
        widget=forms.EmailInput(attrs=_attrs("forgot-email-input", autocomplete="email")),
    )


class SetPasswordForm(forms.Form):
    new_password = forms.CharField(
        label="New password",
        strip=False,
        widget=forms.PasswordInput(
            attrs=_attrs("reset-password-input", autocomplete="new-password")
        ),
    )
    new_password_confirm = forms.CharField(
        label="Confirm new password",
        strip=False,
        widget=forms.PasswordInput(
            attrs=_attrs("reset-confirm-password-input", autocomplete="new-password")
        ),
    )

    def clean(self) -> dict[str, Any]:
        data = super().clean()
        if data.get("new_password") and data.get("new_password") != data.get(
            "new_password_confirm"
        ):
            self.add_error("new_password_confirm", "Passwords don't match.")
        return data


class ChangePasswordForm(SetPasswordForm):
    current_password = forms.CharField(
        label="Current password",
        strip=False,
        widget=forms.PasswordInput(
            attrs=_attrs("change-password-current-input", autocomplete="current-password")
        ),
    )
    field_order = ["current_password", "new_password", "new_password_confirm"]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["new_password"].widget.attrs["data-testid"] = "change-password-new-input"
        self.fields["new_password_confirm"].widget.attrs["data-testid"] = (
            "change-password-confirm-input"
        )


class ProfileForm(forms.Form):
    full_name = forms.CharField(
        label="Full name",
        max_length=50,
        validators=[validators.validate_full_name],
        widget=forms.TextInput(attrs=_attrs("profile-name-input")),
    )
    phone = forms.CharField(
        label="Phone",
        required=False,
        max_length=11,
        validators=[validators.validate_phone],
        widget=forms.TextInput(attrs=_attrs("profile-phone-input")),
    )
