from django.urls import path
from rest_framework import generics, serializers
from rest_framework.decorators import api_view
from rest_framework.request import Request
from rest_framework.response import Response

from . import selectors, services
from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ["id", "kind", "title", "body", "link", "created_at", "read_at"]


class NotificationListAPI(generics.ListAPIView):
    serializer_class = NotificationSerializer

    def get_queryset(self):  # type: ignore[no-untyped-def]
        return selectors.for_user(
            self.request.user, only_unread=self.request.query_params.get("unread") == "true"
        )


@api_view(["POST"])
def read_all(request: Request) -> Response:
    return Response({"updated": services.mark_all_read(request.user)})


@api_view(["GET"])
def unread(request: Request) -> Response:
    return Response({"unread": selectors.unread_count(request.user)})


urlpatterns = [
    path("", NotificationListAPI.as_view(), name="api-notifications"),
    path("unread-count/", unread, name="api-notifications-unread"),
    path("read-all/", read_all, name="api-notifications-read-all"),
]
