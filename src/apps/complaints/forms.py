"""Complaint forms. Field rules come from services.field_errors so web and API agree."""

from typing import Any

from django import forms

from apps.administration.models import Category, Priority

from . import services


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("widget", MultipleFileInput())
        super().__init__(*args, **kwargs)

    def clean(self, data: Any, initial: Any = None) -> list[Any]:
        single = super().clean
        if isinstance(data, list | tuple):
            return [single(d, initial) for d in data if d]
        return [single(data, initial)] if data else []


def _attrs(testid: str, **extra: Any) -> dict[str, Any]:
    return {"class": "form-control form-control-lg", "data-testid": testid, **extra}


class ComplaintForm(forms.Form):
    title = forms.CharField(
        max_length=100,
        widget=forms.TextInput(
            _attrs("complaint-title-input", placeholder="e.g. Wi-Fi down in library")
        ),
    )
    description = forms.CharField(
        max_length=2000,
        widget=forms.Textarea(_attrs("complaint-description-input", rows=6)),
        help_text="30 to 2000 characters. Say what happened, where and since when.",
    )
    category = forms.ModelChoiceField(
        queryset=Category.objects.filter(is_active=True),
        empty_label="Choose a category",
        widget=forms.Select(
            {"class": "form-select form-select-lg", "data-testid": "complaint-category-select"}
        ),
    )
    other_label = forms.CharField(
        label="Describe the category",
        required=False,
        max_length=50,
        widget=forms.TextInput(_attrs("complaint-other-input")),
    )
    priority = forms.ChoiceField(
        choices=[(p.value, p.label) for p in Priority if p != Priority.CRITICAL],
        initial=Priority.MEDIUM,
        widget=forms.Select(
            {"class": "form-select form-select-lg", "data-testid": "complaint-priority-select"}
        ),
    )
    location = forms.CharField(
        required=False,
        max_length=100,
        widget=forms.TextInput(_attrs("complaint-location-input", placeholder="Building / room")),
    )
    is_confidential = forms.BooleanField(
        label="Confidential (only the assigned staff and the department head can see it)",
        required=False,
        widget=forms.CheckboxInput(
            {"class": "form-check-input", "data-testid": "complaint-confidential-checkbox"}
        ),
    )
    is_anonymous = forms.BooleanField(
        label="Hide my name from staff",
        required=False,
        widget=forms.CheckboxInput(
            {"class": "form-check-input", "data-testid": "complaint-anonymous-checkbox"}
        ),
    )
    attachments = MultipleFileField(
        label="Attachments",
        required=False,
        widget=MultipleFileInput(
            {
                "class": "form-control",
                "accept": ".jpg,.jpeg,.png,.pdf",
                "data-testid": "complaint-attachments-input",
            }
        ),
        help_text="Up to 3 files, JPG, PNG or PDF, 5 MB each.",
    )
    confirm_duplicate = forms.BooleanField(
        label="I confirm this is a different issue",
        required=False,
        widget=forms.CheckboxInput(
            {"class": "form-check-input", "data-testid": "complaint-confirm-duplicate-checkbox"}
        ),
    )

    def clean(self) -> dict[str, Any]:
        data = super().clean()
        if self.errors:
            return data
        errors = services.field_errors(
            title=data.get("title", ""),
            description=data.get("description", ""),
            category=data.get("category"),
            priority=data.get("priority", ""),
            location=data.get("location", ""),
            other_label=data.get("other_label", ""),
            is_anonymous=data.get("is_anonymous", False),
        )
        if len(data.get("attachments") or []) > services.MAX_ATTACHMENTS:
            errors.setdefault("attachments", []).append(
                f"Attach at most {services.MAX_ATTACHMENTS} files."
            )
        for field, messages in errors.items():
            for msg in messages:
                self.add_error(field if field in self.fields else None, msg)
        return data


class CommentForm(forms.Form):
    body = forms.CharField(
        label="Add a comment",
        min_length=2,
        max_length=1000,
        widget=forms.Textarea(
            {"class": "form-control", "rows": 3, "data-testid": "comment-body-input"}
        ),
    )
    is_internal = forms.BooleanField(
        label="Internal note (staff only)",
        required=False,
        widget=forms.CheckboxInput(
            {"class": "form-check-input", "data-testid": "comment-internal-checkbox"}
        ),
    )
