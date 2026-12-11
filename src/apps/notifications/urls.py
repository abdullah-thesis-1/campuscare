from django.urls import path

from . import views

app_name = "notifications"

urlpatterns = [
    path("", views.notification_list, name="list"),
    path("read-all/", views.mark_all, name="read_all"),
    path("<uuid:pk>/read/", views.mark_one, name="read"),
]
