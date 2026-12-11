from django.urls import path

from . import api

urlpatterns = [
    path("", api.ComplaintListCreateAPI.as_view(), name="api-complaints"),
    path("suggest/", api.SuggestAPI.as_view(), name="api-complaints-suggest"),
    path("<uuid:pk>/", api.ComplaintDetailAPI.as_view(), name="api-complaint-detail"),
    path("<uuid:pk>/transition/", api.TransitionAPI.as_view(), name="api-complaint-transition"),
    path("<uuid:pk>/comments/", api.CommentListCreateAPI.as_view(), name="api-complaint-comments"),
]
