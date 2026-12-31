from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views import View
from chat.models import Conversation
from items.models import Item
from .forms import ClaimForm
from .models import Claim, ItemBlock, ItemReturn


def _close_conversation(claim):
    conv = Conversation.objects.filter(claim=claim).first()
    if conv and not conv.is_closed:
        conv.is_closed = True
        conv.save(update_fields=["is_closed", "updated_at"])


def _is_blocked(item, user):
    return ItemBlock.objects.filter(item=item, user=user).exists()


class ClaimsDashboardView(LoginRequiredMixin, View):
    """Overview of claims received on the user's found items and claims submitted."""

    def get(self, request):
        received_claims = list(
            Claim.objects.filter(item__user=request.user)
            .select_related(
                "item", "item__category", "claimant", "conversation", "return_record"
            )
            .prefetch_related("item__images")
        )
        sent_claims = list(
            Claim.objects.filter(claimant=request.user)
            .exclude(item__blocked_users__user=request.user)
            .select_related(
                "item", "item__category", "item__user", "conversation", "return_record"
            )
            .prefetch_related("item__images")
        )

        active_received_claims = [
            c for c in received_claims if c.status in Claim.ONGOING_STATUSES
        ]
        past_received_claims = [
            c for c in received_claims if c.status not in Claim.ONGOING_STATUSES
        ]
        active_sent_claims = [
            c for c in sent_claims if c.status in Claim.ONGOING_STATUSES
        ]
        past_sent_claims = [
            c for c in sent_claims if c.status not in Claim.ONGOING_STATUSES
        ]

        return render(
            request,
            "claims/claims_dashboard.html",
            {
                "active_received_claims": active_received_claims,
                "past_received_claims": past_received_claims,
                "active_sent_claims": active_sent_claims,
                "past_sent_claims": past_sent_claims,
            },
        )


class SubmitClaimView(LoginRequiredMixin, View):
    """Allows a user to submit a proof-of-ownership claim on an active found item."""

    def _check_can_claim(self, request, item):
        if _is_blocked(item, request.user):
            raise Http404("Item not found.")

        if item.type != "found" or item.status != "active":
            messages.error(request, "Claims can only be submitted on active found items.")
            return redirect("item_detail_page", item_id=item.id)

        if item.user == request.user:
            messages.error(request, "You cannot claim your own item.")
            return redirect("item_detail_page", item_id=item.id)

        existing = Claim.objects.filter(
            item=item,
            claimant=request.user,
            status__in=Claim.ONGOING_STATUSES,
        ).first()
        if existing:
            messages.info(request, "You already have an ongoing claim for this item.")
            return redirect("claims_dashboard_page")

        ongoing_count = Claim.objects.filter(
            item=item,
            status__in=Claim.ONGOING_STATUSES,
        ).count()
        if ongoing_count >= Claim.MAX_ONGOING_PER_ITEM:
            messages.error(
                request,
                "More than 3 claims can't be made at once. Please try later.",
            )
            return redirect("item_detail_page", item_id=item.id)

        return None

    def get(self, request, item_id):
        item = get_object_or_404(
            Item.objects.select_related("category", "user").prefetch_related("images"),
            id=item_id,
        )
        blocked_response = self._check_can_claim(request, item)
        if blocked_response:
            return blocked_response

        form = ClaimForm()
        return render(request, "claims/submit_claim.html", {"item": item, "form": form})

    def post(self, request, item_id):
        with transaction.atomic():
            item = get_object_or_404(
                Item.objects.select_for_update().select_related("category", "user"),
                id=item_id,
            )
            blocked_response = self._check_can_claim(request, item)
            if blocked_response:
                return blocked_response

            form = ClaimForm(request.POST, request.FILES)
            if form.is_valid():
                try:
                    claim = form.save(commit=False)
                    claim.item = item
                    claim.claimant = request.user
                    claim.status = "pending"
                    claim.save()
                except IntegrityError:
                    messages.info(
                        request, "You already have an ongoing claim for this item."
                    )
                    return redirect("claims_dashboard_page")

                messages.success(
                    request,
                    "Claim submitted! You'll be able to chat once the finder accepts it.",
                )
                return redirect("claims_dashboard_page")

        return render(request, "claims/submit_claim.html", {"item": item, "form": form})


class AcceptClaimView(LoginRequiredMixin, View):
    """Finder accepts a pending claim and opens a private chat thread."""

    def post(self, request, claim_id):
        with transaction.atomic():
            claim = get_object_or_404(
                Claim.objects.select_for_update().select_related("item"),
                id=claim_id,
            )
            if claim.item.user != request.user:
                raise PermissionDenied

            if claim.item.status != "active":
                messages.error(request, "This item is no longer active.")
                return redirect("claims_dashboard_page")

            if claim.status != "pending":
                messages.error(request, "Only pending claims can be accepted.")
                return redirect("claims_dashboard_page")

            if _is_blocked(claim.item, claim.claimant):
                messages.error(request, "This user is blocked on this item.")
                return redirect("claims_dashboard_page")

            claim.status = "accepted"
            claim.save(update_fields=["status", "updated_at"])

            conversation, _ = Conversation.objects.get_or_create(
                claim=claim, defaults={"is_closed": False}
            )
            if conversation.is_closed:
                conversation.is_closed = False
                conversation.save(update_fields=["is_closed", "updated_at"])

        messages.success(request, "Claim accepted! You can now chat with the claimant.")
        return redirect("chat_room_page", conversation_id=conversation.id)


class RejectClaimView(LoginRequiredMixin, View):
    """Finder rejects a claim, freeing up a claim slot."""

    def post(self, request, claim_id):
        with transaction.atomic():
            claim = get_object_or_404(
                Claim.objects.select_for_update().select_related("item"),
                id=claim_id,
            )
            if claim.item.user != request.user:
                raise PermissionDenied

            if claim.item.status != "active" or claim.status not in Claim.ONGOING_STATUSES:
                messages.error(request, "This claim cannot be rejected.")
                return redirect("claims_dashboard_page")

            claim.status = "rejected"
            claim.save(update_fields=["status", "updated_at"])
            _close_conversation(claim)

        messages.info(request, "Claim rejected.")
        return redirect("claims_dashboard_page")


class CloseClaimView(LoginRequiredMixin, View):
    """Finder closes an ongoing claim/chat so another user can claim the item."""

    def post(self, request, claim_id):
        with transaction.atomic():
            claim = get_object_or_404(
                Claim.objects.select_for_update().select_related("item"),
                id=claim_id,
            )
            if claim.item.user != request.user:
                raise PermissionDenied

            if claim.item.status != "active" or claim.status not in Claim.ONGOING_STATUSES:
                messages.error(request, "This claim is already closed.")
                return redirect("claims_dashboard_page")

            claim.status = "closed"
            claim.save(update_fields=["status", "updated_at"])
            _close_conversation(claim)

        messages.info(request, "Chat closed. A claim slot is now available for others.")
        return redirect("claims_dashboard_page")


class BlockClaimantView(LoginRequiredMixin, View):
    """Finder blocks a claimant from viewing or claiming this specific item again."""

    def post(self, request, claim_id):
        with transaction.atomic():
            claim = get_object_or_404(
                Claim.objects.select_for_update().select_related("item", "claimant"),
                id=claim_id,
            )
            if claim.item.user != request.user:
                raise PermissionDenied

            if claim.claimant == request.user:
                messages.error(request, "You cannot block yourself.")
                return redirect("claims_dashboard_page")

            ItemBlock.objects.get_or_create(
                item=claim.item,
                user=claim.claimant,
                defaults={"blocked_by": request.user},
            )

            ongoing = Claim.objects.filter(
                item=claim.item,
                claimant=claim.claimant,
                status__in=Claim.ONGOING_STATUSES,
            )
            for c in ongoing:
                c.status = "closed"
                c.save(update_fields=["status", "updated_at"])
                _close_conversation(c)

        messages.success(
            request,
            f"{claim.claimant.username} has been blocked from viewing or claiming this item.",
        )
        return redirect("claims_dashboard_page")


class UnblockUserView(LoginRequiredMixin, View):
    """Finder removes a per-item block so a user can view/claim the item again."""

    def post(self, request, item_id, user_id):
        item = get_object_or_404(Item, id=item_id, user=request.user)
        deleted, _ = ItemBlock.objects.filter(item=item, user_id=user_id).delete()
        if deleted:
            messages.success(request, "User unblocked for this item.")
        return redirect("item_detail_page", item_id=item.id)


class ConfirmReturnView(LoginRequiredMixin, View):
    """Handles dual confirmation: finder marks returned, owner marks received."""

    def post(self, request, claim_id):
        redirect_conv_id = None
        with transaction.atomic():
            claim = get_object_or_404(
                Claim.objects.select_for_update().select_related("item", "item__user", "claimant"),
                id=claim_id,
            )
            item = Item.objects.select_for_update().get(pk=claim.item_id)

            is_finder = item.user == request.user
            is_owner = claim.claimant == request.user
            if not (is_finder or is_owner):
                raise PermissionDenied

            if is_owner and _is_blocked(item, request.user):
                raise Http404("Item not found.")

            conv = Conversation.objects.filter(claim=claim).first()
            redirect_conv_id = conv.id if conv else None

            if item.status != "active" or claim.status != "accepted":
                messages.error(
                    request, "Handover can only be confirmed on an accepted active claim."
                )
                if redirect_conv_id:
                    return redirect("chat_room_page", conversation_id=redirect_conv_id)
                return redirect("claims_dashboard_page")

            return_record, _ = ItemReturn.objects.get_or_create(claim=claim)
            if is_finder:
                return_record.finder_confirmed = True
            if is_owner:
                return_record.owner_confirmed = True

            if return_record.finder_confirmed and return_record.owner_confirmed:
                return_record.status = "confirmed"
                return_record.returned_at = timezone.now()
                return_record.save()

                item.status = "resolved"
                item.save(update_fields=["status", "updated_at"])

                _close_conversation(claim)

                other_claims = Claim.objects.filter(
                    item=item, status__in=Claim.ONGOING_STATUSES
                ).exclude(pk=claim.pk)
                for other in other_claims:
                    other.status = "closed"
                    other.save(update_fields=["status", "updated_at"])
                    _close_conversation(other)

                messages.success(
                    request,
                    "Handover confirmed by both parties! Item is now resolved and Reward Finder is unlocked.",
                )
            else:
                return_record.save()
                if is_finder:
                    messages.info(
                        request,
                        "Marked as returned. Waiting for the owner to mark it as received.",
                    )
                else:
                    messages.info(
                        request,
                        "Marked as received. Waiting for the finder to mark it as returned.",
                    )

        if redirect_conv_id:
            return redirect("chat_room_page", conversation_id=redirect_conv_id)
        return redirect("claims_dashboard_page")


class RewardFinderPlaceholderView(LoginRequiredMixin, View):
    """Unlocked once handover is confirmed; payment gateway integration comes next."""

    def get(self, request, claim_id):
        claim = get_object_or_404(
            Claim.objects.select_related("item", "item__user", "claimant", "return_record"),
            id=claim_id,
        )
        return_record = getattr(claim, "return_record", None)
        if claim.claimant != request.user or not return_record or return_record.status != "confirmed":
            raise PermissionDenied("Reward Finder is only available after handover is confirmed.")

        return render(
            request,
            "claims/reward_placeholder.html",
            {"claim": claim, "item": claim.item, "return_record": return_record},
        )
