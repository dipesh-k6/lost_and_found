from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, render, redirect
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views import View
from claims.forms import ClaimForm
from claims.models import Claim, ItemBlock
from .forms import ItemForm, ItemImageForm
from .models import Item, ItemImage


class FoundItemView(LoginRequiredMixin, View):
    """logic to handle submitted found item"""

    def get(self, request):
        formitem = ItemForm()
        formimage = ItemImageForm(require_image=True)
        return render(
            request,
            "core/dashboard.html",
            {"submit_found_form": formitem, "image_form": formimage},
        )

    def post(self, request):
        formitem = ItemForm(request.POST)
        formimage = ItemImageForm(request.POST, request.FILES, require_image=True)

        if formitem.is_valid() and formimage.is_valid():
            item_data = formitem.save(commit=False)
            item_data.user = request.user
            item_data.type = "found"

            image_data = formimage.save(commit=False)
            image_data.item = item_data

            item_data.save()
            image_data.save()
            return redirect("dashboard_page")
        return render(
            request,
            "core/dashboard.html",
            {"submit_found_form": formitem, "image_form": formimage},
        )


class LostItemView(LoginRequiredMixin, View):
    """logic to handle reported lost item"""

    def get(self, request):
        formitem = ItemForm()
        formimage = ItemImageForm()
        return render(
            request,
            "core/dashboard.html",
            {"report_lost_form": formitem, "image_form": formimage},
        )

    def post(self, request):
        formitem = ItemForm(request.POST)
        formimage = ItemImageForm(request.POST, request.FILES)

        if formitem.is_valid() and formimage.is_valid():
            item_data = formitem.save(commit=False)
            item_data.user = request.user
            item_data.type = "lost"
            item_data.save()

            if formimage.cleaned_data.get("image"):
                image_data = formimage.save(commit=False)
                image_data.item = item_data
                image_data.save()

            return redirect("dashboard_page")
        return render(
            request,
            "core/dashboard.html",
            {"report_lost_form": formitem, "image_form": formimage},
        )


class EditItem(LoginRequiredMixin, View):
    """logic to handle editing items and images"""

    def get(self, request, item_id):
        item = get_object_or_404(Item, id=item_id, user=request.user)
        item_image = ItemImage.objects.filter(item=item).first()

        formitem = ItemForm(instance=item)
        formimage = ItemImageForm(
            instance=item_image,
            require_image=(item.type == "found"),
        )

        return render(
            request,
            "core/dashboard.html",
            {"edit_item_form": formitem, "image_form": formimage, "item": item},
        )

    def post(self, request, item_id):
        item = get_object_or_404(Item, id=item_id, user=request.user)
        existing_image = ItemImage.objects.filter(item=item).first()

        formitem = ItemForm(request.POST, instance=item)
        formimage = ItemImageForm(
            request.POST,
            request.FILES,
            instance=existing_image,
            require_image=(item.type == "found"),
        )

        if formitem.is_valid() and formimage.is_valid():
            item_data = formitem.save()

            if "image" in formimage.changed_data:
                if formimage.cleaned_data.get("image"):
                    image_data = formimage.save(commit=False)
                    image_data.item = item_data
                    image_data.save()
                elif existing_image:
                    existing_image.delete()

            return redirect("dashboard_page")

        return render(
            request,
            "core/dashboard.html",
            {"edit_item_form": formitem, "image_form": formimage, "item": item},
        )


class DeleteItem(LoginRequiredMixin, View):
    """logic to handle deleting items"""

    def post(self, request, item_id):
        item = get_object_or_404(Item, id=item_id, user=request.user)
        item.delete()
        return redirect("dashboard_page")


class ItemDetailView(View):
    """Full item detail page; hides specific_location on found items from non-owners."""

    def get(self, request, item_id):
        item = get_object_or_404(
            Item.objects.select_related("category", "user").prefetch_related("images"),
            id=item_id,
        )
        is_owner = request.user.is_authenticated and item.user_id == request.user.id

        if (
            request.user.is_authenticated
            and not is_owner
            and ItemBlock.objects.filter(item=item, user=request.user).exists()
        ):
            raise Http404("Item not found.")

        show_specific_location = item.type != "found" or is_owner

        ongoing_claims_count = 0
        user_ongoing_claim = None
        user_resolved_claim = None
        blocked_users = []
        claim_form = None
        can_claim = False
        claims_full = False

        if item.type == "found":
            ongoing_claims_count = Claim.objects.filter(
                item=item, status__in=Claim.ONGOING_STATUSES
            ).count()
            claims_full = ongoing_claims_count >= Claim.MAX_ONGOING_PER_ITEM

            if is_owner:
                blocked_users = ItemBlock.objects.filter(item=item).select_related("user")
            elif request.user.is_authenticated:
                user_ongoing_claim = (
                    Claim.objects.filter(
                        item=item,
                        claimant=request.user,
                        status__in=Claim.ONGOING_STATUSES,
                    )
                    .select_related("conversation", "return_record")
                    .first()
                )
                user_resolved_claim = (
                    Claim.objects.filter(
                        item=item,
                        claimant=request.user,
                        return_record__status="confirmed",
                    )
                    .select_related("return_record", "conversation")
                    .first()
                )

            if (
                item.status == "active"
                and not is_owner
                and not user_ongoing_claim
                and not claims_full
            ):
                can_claim = True
                if request.user.is_authenticated:
                    claim_form = ClaimForm()

        return render(
            request,
            "items/item_detail.html",
            {
                "item": item,
                "is_owner": is_owner,
                "show_specific_location": show_specific_location,
                "ongoing_claims_count": ongoing_claims_count,
                "max_claims": Claim.MAX_ONGOING_PER_ITEM,
                "claims_full": claims_full,
                "user_ongoing_claim": user_ongoing_claim,
                "user_resolved_claim": user_resolved_claim,
                "blocked_users": blocked_users,
                "claim_form": claim_form,
                "can_claim": can_claim,
            },
        )
