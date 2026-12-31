from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, render, redirect
from django.views import View
from chat.models import Conversation
from claims.forms import ClaimForm
from claims.models import Claim, ItemBlock
from .forms import CategorySuggestionForm, ItemForm, ItemImageForm
from .matching import find_potential_matches
from .models import Category, CategorySuggestion, Item, ItemImage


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
            messages.success(
                request,
                "Found item submitted! Check below for any potential matching lost reports.",
            )
            return redirect("item_detail_page", item_id=item_data.id)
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

            messages.success(
                request,
                "Lost item reported! Check below for any potential matching found items.",
            )
            return redirect("item_detail_page", item_id=item_data.id)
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

        potential_matches = []
        if is_owner and item.status == "active":
            potential_matches = find_potential_matches(item, viewer=request.user)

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
                "potential_matches": potential_matches,
            },
        )


class UpdateItemStatusView(LoginRequiredMixin, View):
    """Owner-only toggle between active and cancelled (resolved items stay locked)."""

    def post(self, request, item_id):
        new_status = request.POST.get("status", "").strip()
        if new_status not in ("active", "cancelled"):
            messages.error(request, "Invalid status update.")
            return redirect("item_detail_page", item_id=item_id)

        with transaction.atomic():
            item = get_object_or_404(
                Item.objects.select_for_update(), id=item_id, user=request.user
            )
            if item.status == "resolved":
                messages.error(request, "Resolved items cannot be reopened or cancelled.")
                return redirect("item_detail_page", item_id=item.id)

            item.status = new_status
            item.save(update_fields=["status", "updated_at"])

            if new_status == "cancelled":
                ongoing_claims = Claim.objects.filter(
                    item=item, status__in=Claim.ONGOING_STATUSES
                )
                for claim in ongoing_claims:
                    claim.status = "closed"
                    claim.save(update_fields=["status", "updated_at"])
                    conv = Conversation.objects.filter(claim=claim).first()
                    if conv and not conv.is_closed:
                        conv.is_closed = True
                        conv.save(update_fields=["is_closed", "updated_at"])
                messages.info(request, "Item marked as cancelled and any ongoing claims were closed.")
            else:
                messages.success(request, "Item reopened and is now active again.")

        next_url = request.POST.get("next", "")
        if next_url == "profile":
            return redirect("user_page", username=request.user.username, userid=request.user.id)
        return redirect("item_detail_page", item_id=item.id)


class SuggestCategoryView(LoginRequiredMixin, View):
    """Allows logged-in users to suggest a new item category for admin approval."""

    def get(self, request):
        form = CategorySuggestionForm()
        suggestions = CategorySuggestion.objects.filter(suggested_by=request.user)
        return render(
            request,
            "items/suggest_category.html",
            {"form": form, "suggestions": suggestions},
        )

    def post(self, request):
        form = CategorySuggestionForm(request.POST)
        if form.is_valid():
            suggestion = form.save(commit=False)
            suggestion.suggested_by = request.user
            suggestion.save()
            messages.success(
                request,
                f'Category suggestion "{suggestion.name}" submitted for admin review.',
            )
            return redirect("suggest_category_page")

        suggestions = CategorySuggestion.objects.filter(suggested_by=request.user)
        return render(
            request,
            "items/suggest_category.html",
            {"form": form, "suggestions": suggestions},
        )


class ReviewCategorySuggestionsView(LoginRequiredMixin, UserPassesTestMixin, View):
    """Staff-only page to review pending category suggestions and act inline."""

    def test_func(self):
        return self.request.user.is_staff

    def get(self, request):
        suggestions = list(
            CategorySuggestion.objects.select_related("suggested_by", "reviewed_by")
        )
        pending_suggestions = [s for s in suggestions if s.status == "pending"]
        reviewed_suggestions = [s for s in suggestions if s.status != "pending"]
        return render(
            request,
            "items/review_category_suggestions.html",
            {
                "pending_suggestions": pending_suggestions,
                "reviewed_suggestions": reviewed_suggestions,
            },
        )


class ActOnCategorySuggestionView(LoginRequiredMixin, UserPassesTestMixin, View):
    """Staff-only POST endpoint to approve or reject a single category suggestion."""

    def test_func(self):
        return self.request.user.is_staff

    def post(self, request, suggestion_id):
        action = request.POST.get("action", "").strip()
        if action not in ("approve", "reject"):
            messages.error(request, "Invalid action.")
            return redirect("review_category_suggestions_page")

        with transaction.atomic():
            suggestion = get_object_or_404(
                CategorySuggestion.objects.select_for_update(), id=suggestion_id
            )
            if suggestion.status != "pending":
                messages.info(request, "This suggestion has already been reviewed.")
                return redirect("review_category_suggestions_page")

            if action == "approve":
                existing = Category.objects.filter(name__iexact=suggestion.name).first()
                if not existing:
                    Category.objects.create(name=suggestion.name.title())
                suggestion.status = "approved"
                suggestion.reviewed_by = request.user
                suggestion.save(update_fields=["status", "reviewed_by", "updated_at"])
                messages.success(
                    request,
                    f'Approved "{suggestion.name}" — it is now available as a category.',
                )
            else:
                suggestion.status = "rejected"
                suggestion.reviewed_by = request.user
                suggestion.save(update_fields=["status", "reviewed_by", "updated_at"])
                messages.info(request, f'Rejected "{suggestion.name}".')

        return redirect("review_category_suggestions_page")
