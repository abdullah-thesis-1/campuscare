from django.urls import path

from . import views

app_name = "complaints"

urlpatterns = [
    path("", views.my_complaints, name="mine"),
    path("new/", views.new_complaint, name="new"),
    path("queue/", views.queue, name="queue"),
    path("search/", views.search, name="search"),
    path("<uuid:pk>/", views.detail, name="detail"),
    path("<uuid:pk>/status/", views.change_status, name="status"),
    path("<uuid:pk>/comments/", views.add_comment, name="comment"),
    path("<uuid:pk>/attachments/<uuid:att>/", views.attachment, name="attachment"),
]
