from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from . import selectors, services


@login_required
def notification_list(request: HttpRequest) -> HttpResponse:
    only_unread = request.GET.get("filter") == "unread"
    page = Paginator(selectors.for_user(request.user, only_unread=only_unread), 20).get_page(
        request.GET.get("page")
    )
    return render(request, "notifications/list.html", {"page": page, "only_unread": only_unread})


@login_required
@require_POST
def mark_all(request: HttpRequest) -> HttpResponse:
    services.mark_all_read(request.user)
    return redirect("notifications:list")


@login_required
@require_POST
def mark_one(request: HttpRequest, pk: str) -> HttpResponse:
    services.mark_read(request.user, pk)
    return redirect(request.POST.get("next") or "notifications:list")
