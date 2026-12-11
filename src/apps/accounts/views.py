"""Account pages. Views only handle HTTP; rules live in services.py."""

import json

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.http import require_POST

from apps.administration.models import AuditLog
from apps.administration.services import audit
from apps.core.exceptions import DomainError

from . import services
from .exceptions import EmailNotVerified
from .forms import (
    ChangePasswordForm,
    EmailOnlyForm,
    LoginForm,
    ProfileForm,
    RegisterForm,
    SetPasswordForm,
)
from .models import AccountToken


def register(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        return redirect("core:home")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        user = services.register_student(
            full_name=d["full_name"],
            email=d["email"],
            student_id=d["student_id"],
            password=d["password"],
            department=d["department"],
            phone=d["phone"],
        )
        request.session["verify_email"] = user.email
        return redirect("accounts:verify_sent")
    return render(request, "accounts/register.html", {"form": form})


def verify_sent(request: HttpRequest) -> HttpResponse:
    email = request.session.get("verify_email", "")
    if request.method == "POST":
        try:
            services.resend_verification(email)
            messages.success(request, "We sent a new link. Check your inbox.")
        except DomainError as err:
            messages.error(request, err.message)
        return redirect("accounts:verify_sent")
    return render(request, "accounts/verify_sent.html", {"email": email})


def verify(request: HttpRequest, token: str) -> HttpResponse:
    try:
        services.verify_email(token)
    except DomainError as err:
        return render(
            request,
            "accounts/verify_result.html",
            {"ok": False, "message": err.message},
            status=400,
        )
    return render(request, "accounts/verify_result.html", {"ok": True})


@method_decorator(transaction.non_atomic_requests, name="dispatch")
class LoginView(View):
    """Not atomic: failed-attempt counters must be saved even when login fails."""

    template = "accounts/login.html"

    def get(self, request: HttpRequest) -> HttpResponse:
        if request.user.is_authenticated:
            return redirect("core:home")
        return render(request, self.template, {"form": LoginForm()})

    def post(self, request: HttpRequest) -> HttpResponse:
        form = LoginForm(request.POST)
        error, can_resend = None, False
        if form.is_valid():
            try:
                user = services.authenticate_user(
                    form.cleaned_data["email"], form.cleaned_data["password"], request
                )
            except EmailNotVerified as err:
                error, can_resend = err.message, True
                request.session["verify_email"] = form.cleaned_data["email"]
            except DomainError as err:
                error = err.message
                left = err.details.get("attempts_left")
                if left is not None and left <= 2:
                    error += (
                        f" {left} attempt{'s' if left != 1 else ''} left before a 15-minute lock."
                    )
            else:
                login(request, user, backend="apps.accounts.backends.EmailBackend")
                if form.cleaned_data.get("remember_me"):
                    request.session.set_expiry(settings.REMEMBER_ME_AGE)
                nxt = request.GET.get("next", "")
                return redirect(
                    nxt if nxt.startswith("/") and not nxt.startswith("//") else "core:home"
                )
        return render(
            request,
            self.template,
            {"form": form, "error": error, "can_resend": can_resend},
            status=400,
        )


@require_POST
def logout_view(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        audit(AuditLog.Event.LOGOUT, actor=request.user, request=request)
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect("accounts:login")


def forgot_password(request: HttpRequest) -> HttpResponse:
    form = EmailOnlyForm(request.POST or None)
    sent = False
    if request.method == "POST" and form.is_valid():
        services.request_password_reset(form.cleaned_data["email"])
        sent = True
    return render(request, "accounts/forgot.html", {"form": form, "sent": sent})


def reset_password(request: HttpRequest, token: str) -> HttpResponse:
    try:
        tok = services.peek_token(token, AccountToken.Purpose.RESET_PASSWORD)
    except DomainError as err:
        return render(request, "accounts/reset.html", {"invalid": err.message}, status=400)
    form = SetPasswordForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            services.reset_password(token, form.cleaned_data["new_password"], request)
        except ValidationError as err:
            form.add_error("new_password", err)
        except DomainError as err:
            return render(request, "accounts/reset.html", {"invalid": err.message}, status=400)
        else:
            messages.success(request, "Password updated. Log in with your new password.")
            return redirect("accounts:login")
    return render(
        request,
        "accounts/reset.html",
        {"form": form, "email": tok.user.email, "expires_at": tok.expires_at},
    )


@login_required
def profile(request: HttpRequest) -> HttpResponse:
    user = request.user
    pform = ProfileForm(initial={"full_name": user.full_name, "phone": user.phone})
    cform = ChangePasswordForm()
    if request.method == "POST" and request.POST.get("action") == "profile":
        pform = ProfileForm(request.POST)
        if pform.is_valid():
            services.update_profile(user, **pform.cleaned_data)
            messages.success(request, "Profile saved.")
            return redirect("accounts:profile")
    elif request.method == "POST" and request.POST.get("action") == "password":
        cform = ChangePasswordForm(request.POST)
        if cform.is_valid():
            try:
                services.change_password(
                    user,
                    cform.cleaned_data["current_password"],
                    cform.cleaned_data["new_password"],
                    request,
                )
            except ValidationError as err:
                cform.add_error("new_password", err)
            except DomainError as err:
                cform.add_error("current_password", err.message)
            else:
                login(
                    request, user, backend="apps.accounts.backends.EmailBackend"
                )  # keep session after change
                messages.success(request, "Password changed.")
                return redirect("accounts:profile")
    return render(request, "accounts/profile.html", {"pform": pform, "cform": cform})


@login_required
def export_data(request: HttpRequest) -> HttpResponse:
    data = services.export_user_data(request.user)
    audit(AuditLog.Event.EXPORT, actor=request.user, details={"what": "own data"}, request=request)
    resp = HttpResponse(json.dumps(data, indent=2, default=str), content_type="application/json")
    resp["Content-Disposition"] = 'attachment; filename="campuscare-my-data.json"'
    return resp


@login_required
@require_POST
def deactivate(request: HttpRequest) -> HttpResponse:
    if request.POST.get("confirm") != "on":
        messages.error(request, "Tick 'I understand' to deactivate your account.")
        return redirect("accounts:profile")
    services.deactivate_account(request.user, request=request)
    logout(request)
    messages.info(request, "Your account is deactivated.")
    return redirect("accounts:login")
