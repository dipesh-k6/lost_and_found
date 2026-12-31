from django.contrib.auth.models import User
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.utils.dateparse import parse_date
from items.models import Category, Item
from claims.models import Claim
from django.db.models import Count, Q
from .auth import user_only


def dashboard(request):
    query = request.GET.get("q", "").strip()
    category_id = request.GET.get("category", "").strip()
    district = request.GET.get("district", "").strip()
    item_type = request.GET.get("type", "").strip()
    date_from_str = request.GET.get("date_from", "").strip()
    date_to_str = request.GET.get("date_to", "").strip()

    date_from = parse_date(date_from_str) if date_from_str else None
    date_to = parse_date(date_to_str) if date_to_str else None

    found_items = Item.objects.filter(type="found", status="active")
    lost_items = Item.objects.filter(type="lost", status="active")

    if query:
        # Exclude specific_location on found items so hidden proof details can't be probed
        found_search = (
            Q(title__icontains=query)
            | Q(description__icontains=query)
            | Q(district__icontains=query)
            | Q(city__icontains=query)
            | Q(category__name__icontains=query)
        )
        lost_search = found_search | Q(specific_location__icontains=query)
        found_items = found_items.filter(found_search)
        lost_items = lost_items.filter(lost_search)

    if category_id.isdigit():
        found_items = found_items.filter(category_id=int(category_id))
        lost_items = lost_items.filter(category_id=int(category_id))

    if district:
        found_items = found_items.filter(district__iexact=district)
        lost_items = lost_items.filter(district__iexact=district)

    if date_from:
        found_items = found_items.filter(date__gte=date_from)
        lost_items = lost_items.filter(date__gte=date_from)

    if date_to:
        found_items = found_items.filter(date__lte=date_to)
        lost_items = lost_items.filter(date__lte=date_to)

    if item_type == "found":
        lost_items = lost_items.none()
    elif item_type == "lost":
        found_items = found_items.none()

    if request.user.is_authenticated:
        found_items = found_items.exclude(blocked_users__user=request.user)
        lost_items = lost_items.exclude(blocked_users__user=request.user)

    found_items = (
        found_items.select_related("category")
        .prefetch_related("images")
        .annotate(
            ongoing_claims_count=Count(
                "claims",
                filter=Q(claims__status__in=Claim.ONGOING_STATUSES),
                distinct=True,
            )
        )
        .order_by("-date")
    )
    lost_items = (
        lost_items.select_related("category")
        .prefetch_related("images")
        .order_by("-date")
    )

    categories = Category.objects.all()
    districts = (
        Item.objects.filter(status="active")
        .values_list("district", flat=True)
        .distinct()
        .order_by("district")
    )
    has_active_filters = any(
        [query, category_id, district, item_type, date_from, date_to]
    )

    return render(request, "core/dashboard.html", {
        "found_items": found_items,
        "lost_items": lost_items,
        "query": query,
        "categories": categories,
        "districts": districts,
        "selected_category": category_id,
        "selected_district": district,
        "selected_type": item_type,
        "date_from": date_from_str if date_from else "",
        "date_to": date_to_str if date_to else "",
        "has_active_filters": has_active_filters,
        "show_found": item_type != "lost",
        "show_lost": item_type != "found",
    })


@login_required
@user_only
def user_page(request, username, userid):
    verify_username = request.user.username
    verify_userid = request.user.id

    if username == verify_username and userid == verify_userid:
        user_items = (
            Item.objects.filter(user=verify_userid)
            .select_related("category")
            .prefetch_related("images")
            .annotate(
                ongoing_claims_count=Count(
                    "claims",
                    filter=Q(claims__status__in=Claim.ONGOING_STATUSES),
                    distinct=True,
                )
            )
            .order_by("-date")
        )
        return render(
            request,
            "core/dashboard.html",
            {"user_verified": True, "user_items": user_items},
        )
    else:
        return redirect("dashboard_page")
