from django.conf import settings
from django.urls import path
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response


@api_view(["GET"])
@permission_classes([AllowAny])
def version(request: Request) -> Response:
    return Response(
        {"name": "CampusCare", "version": "0.1.0", "build": getattr(settings, "BUILD_SHA", "local")}
    )


urlpatterns = [path("version/", version, name="api-version")]
