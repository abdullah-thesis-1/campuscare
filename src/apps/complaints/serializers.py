from typing import Any

from rest_framework import serializers

from apps.administration.models import Category, Priority

from . import policies
from .models import Complaint, ComplaintComment, ComplaintStatusHistory, Status


class ComplaintCreateSerializer(serializers.Serializer):
    title = serializers.CharField(min_length=10, max_length=100)
    description = serializers.CharField(min_length=30, max_length=2000)
    category = serializers.PrimaryKeyRelatedField(queryset=Category.objects.filter(is_active=True))
    priority = serializers.ChoiceField(choices=Priority.choices, default=Priority.MEDIUM)
    location = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    other_label = serializers.CharField(max_length=50, required=False, allow_blank=True, default="")
    is_confidential = serializers.BooleanField(required=False, default=False)
    is_anonymous = serializers.BooleanField(required=False, default=False)
    confirm_duplicate = serializers.BooleanField(required=False, default=False)
    attachments = serializers.ListField(
        child=serializers.FileField(), required=False, default=list, max_length=3
    )


class TransitionSerializer(serializers.Serializer):
    to_status = serializers.ChoiceField(choices=Status.choices)
    note = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")
    assignee = serializers.UUIDField(required=False, allow_null=True, default=None)
    rating = serializers.IntegerField(required=False, allow_null=True, default=None)
    feedback = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class SuggestSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=100, allow_blank=True)
    description = serializers.CharField(max_length=2000, allow_blank=True)


class HistorySerializer(serializers.ModelSerializer):
    actor = serializers.SerializerMethodField()

    class Meta:
        model = ComplaintStatusHistory
        fields = ["from_status", "to_status", "actor", "note", "created_at"]

    def get_actor(self, obj: ComplaintStatusHistory) -> str:
        return obj.actor.full_name if obj.actor else "System"


class CommentSerializer(serializers.ModelSerializer):
    author = serializers.CharField(source="author.full_name", read_only=True)

    class Meta:
        model = ComplaintComment
        fields = ["id", "author", "body", "is_internal", "created_at"]
        read_only_fields = ["id", "author", "created_at"]


class ComplaintSerializer(serializers.ModelSerializer):
    category = serializers.CharField(source="category_label", read_only=True)
    department = serializers.CharField(source="department.name", read_only=True)
    assignee = serializers.SerializerMethodField()
    student = serializers.SerializerMethodField()
    actions = serializers.SerializerMethodField()

    class Meta:
        model = Complaint
        fields = [
            "id",
            "reference_no",
            "title",
            "description",
            "category",
            "priority",
            "location",
            "status",
            "department",
            "assignee",
            "student",
            "is_confidential",
            "is_anonymous",
            "first_response_due",
            "resolution_due",
            "sla_breached",
            "escalation_level",
            "resolution_note",
            "reopen_count",
            "created_at",
            "updated_at",
            "actions",
        ]

    def _viewer(self) -> Any:
        return self.context["request"].user

    def get_assignee(self, obj: Complaint) -> str | None:
        return obj.assignee.full_name if obj.assignee else None

    def get_student(self, obj: Complaint) -> str:
        return policies.student_label(self._viewer(), obj)

    def get_actions(self, obj: Complaint) -> list[str]:
        return [dst for dst, _label in policies.available_actions(self._viewer(), obj)]


class ComplaintDetailSerializer(ComplaintSerializer):
    history = HistorySerializer(many=True, read_only=True)

    class Meta(ComplaintSerializer.Meta):
        fields = [*ComplaintSerializer.Meta.fields, "history"]
