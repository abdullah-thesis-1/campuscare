"""Complaints REST API (/api/v1/complaints/), constitution Art. 8.1."""

from typing import Any

from django.db.models import Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.administration.models import Category
from apps.core.exceptions import error_body

from . import policies, services
from .models import OPEN_STATUSES, Complaint
from .serializers import (
    CommentSerializer,
    ComplaintCreateSerializer,
    ComplaintDetailSerializer,
    ComplaintSerializer,
    SuggestSerializer,
    TransitionSerializer,
)

ORDERING = {
    "created_at",
    "-created_at",
    "resolution_due",
    "-resolution_due",
    "priority",
    "-priority",
}


class ComplaintListCreateAPI(generics.ListAPIView):
    serializer_class = ComplaintSerializer
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_queryset(self) -> Any:
        qs = policies.visible_complaints(self.request.user)
        p = self.request.query_params
        if p.get("status") == "OPEN":
            qs = qs.filter(status__in=OPEN_STATUSES)
        elif p.get("status"):
            qs = qs.filter(status=p["status"])
        if p.get("priority"):
            qs = qs.filter(priority=p["priority"])
        if p.get("category"):
            qs = qs.filter(category__name=p["category"])
        if p.get("search"):
            s = p["search"]
            qs = qs.filter(Q(title__icontains=s) | Q(reference_no__icontains=s))
        ordering = p.get("ordering", "-created_at")
        return qs.order_by(ordering if ordering in ORDERING else "-created_at")

    @extend_schema(request=ComplaintCreateSerializer, responses={201: ComplaintDetailSerializer})
    def post(self, request: Request) -> Response:
        s = ComplaintCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = dict(s.validated_data)
        files = d.pop("attachments", [])
        complaint = services.submit_complaint(request.user, files=files, **d)  # type: ignore[arg-type]
        body = ComplaintDetailSerializer(complaint, context={"request": request}).data
        return Response(
            body,
            status=status.HTTP_201_CREATED,
            headers={"Location": f"/api/v1/complaints/{complaint.pk}/"},
        )


class ComplaintDetailAPI(generics.RetrieveAPIView):
    serializer_class = ComplaintDetailSerializer

    def get_queryset(self) -> Any:
        return policies.visible_complaints(self.request.user).prefetch_related("history__actor")


class TransitionAPI(APIView):
    @extend_schema(request=TransitionSerializer, responses={200: ComplaintDetailSerializer})
    def post(self, request: Request, pk: str) -> Response:
        complaint = get_object_or_404(policies.visible_complaints(request.user), pk=pk)
        s = TransitionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        assignee = User.objects.filter(pk=d["assignee"]).first() if d["assignee"] else None
        complaint = services.transition(
            complaint,
            request.user,
            d["to_status"],
            note=d["note"],
            assignee=assignee,
            rating=d["rating"],
            feedback=d["feedback"],
            request=request,
        )
        return Response(ComplaintDetailSerializer(complaint, context={"request": request}).data)


class CommentListCreateAPI(APIView):
    def _complaint(self, request: Request, pk: str) -> Complaint:
        return get_object_or_404(policies.visible_complaints(request.user), pk=pk)

    @extend_schema(responses={200: CommentSerializer(many=True)})
    def get(self, request: Request, pk: str) -> Response:
        c = self._complaint(request, pk)
        comments = c.comments.select_related("author")
        if not policies.is_staff_side(request.user):
            comments = comments.filter(is_internal=False)
        return Response(CommentSerializer(comments, many=True).data)

    @extend_schema(request=CommentSerializer, responses={201: CommentSerializer})
    def post(self, request: Request, pk: str) -> Response:
        c = self._complaint(request, pk)
        s = CommentSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        comment = services.add_comment(
            c,
            request.user,  # type: ignore[arg-type]
            s.validated_data["body"],
            internal=s.validated_data.get("is_internal", False),
        )
        return Response(CommentSerializer(comment).data, status=status.HTTP_201_CREATED)


class SuggestAPI(APIView):
    """AI category and priority suggestion for the complaint form (Art. 9.7)."""

    @extend_schema(request=SuggestSerializer)
    def post(self, request: Request) -> Response:
        s = SuggestSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        title, description = s.validated_data["title"], s.validated_data["description"]
        if len(f"{title} {description}".strip()) < 15:
            return Response({"category": None, "confidence": 0, "priority": None})
        try:
            result = services.record_suggestion(request.user, title, description)
        except Exception:  # AI failure must never break the form (Art. 9.7)
            return Response(
                error_body("AI_UNAVAILABLE", "Suggestions are unavailable right now."),
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        category_id = None
        if result.category:
            cat = Category.objects.filter(name=result.category, is_active=True).first()
            category_id = str(cat.pk) if cat else None
        return Response(
            {
                "category": result.category,
                "category_id": category_id,
                "confidence": result.confidence,
                "priority": result.priority,
                "priority_reason": result.priority_reason,
                "model_version": result.model_version,
            }
        )
