from django.contrib.auth.models import User
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from items.models import Item
from django.db.models import Q
from .auth import user_only


def dashboard(request):
    query = request.GET.get("q", "").strip()

    found_items = Item.objects.filter(
        type="found",
        status="active"
    )
    lost_items = Item.objects.filter(
        type="lost",
        status="active"
    )

    if query:
        search_filter = (
            Q(title__icontains=query)
            | Q(description__icontains=query)
            | Q(district__icontains=query)
            | Q(city__icontains=query)
            | Q(specific_location__icontains=query)
            | Q(category__name__icontains=query)
        )

        found_items = found_items.filter(search_filter)
        lost_items = lost_items.filter(search_filter)

    found_items = (
        found_items.select_related("category")
        .prefetch_related("images")
        .order_by("-date")
    )
    lost_items = (
        lost_items.select_related("category")
        .prefetch_related("images")
        .order_by("-date")
    )

    return render(request, "core/dashboard.html", {
        "found_items": found_items,
        "lost_items": lost_items,
        "query": query,
    })


@login_required
@user_only
def user_page(request, username, userid):
    verify_username = request.user.username
    verify_userid = request.user.id

    if username == verify_username and userid == verify_userid:
        user_items = Item.objects.filter(user=verify_userid)
        return render(
            request,
            "core/dashboard.html",
            {"user_verified": True, "user_items": user_items},
        )
    else:
        return redirect("dashboard_page")
