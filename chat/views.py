import json
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views import View
from claims.models import ItemBlock
from .forms import MessageForm
from .models import Conversation, Message


def _get_participant_conversation(request, conversation_id):
    conversation = get_object_or_404(
        Conversation.objects.select_related(
            "claim",
            "claim__item",
            "claim__item__user",
            "claim__item__category",
            "claim__claimant",
        ),
        id=conversation_id,
    )
    claim = conversation.claim
    is_finder = claim.item.user == request.user
    is_owner = claim.claimant == request.user

    if not (is_finder or is_owner):
        raise PermissionDenied

    if is_owner and ItemBlock.objects.filter(item=claim.item, user=request.user).exists():
        raise Http404("Conversation not found.")

    return conversation, is_finder, is_owner


def _serialize_message(msg, current_user):
    local_time = timezone.localtime(msg.created_at)
    return {
        "id": msg.id,
        "sender": msg.sender.username,
        "is_mine": msg.sender_id == current_user.id,
        "body": msg.body,
        "created_at": local_time.strftime("%b %d, %H:%M"),
    }


def _status_payload(conversation):
    claim = conversation.claim
    return_record = getattr(claim, "return_record", None)
    return {
        "conversation_closed": conversation.is_closed,
        "claim_status": claim.status,
        "item_status": claim.item.status,
        "finder_confirmed": bool(return_record and return_record.finder_confirmed),
        "owner_confirmed": bool(return_record and return_record.owner_confirmed),
        "return_status": return_record.status if return_record else "pending",
    }


class InboxView(LoginRequiredMixin, View):
    """Lists all conversations for the authenticated user with unread counts."""

    def get(self, request):
        conversations = (
            Conversation.objects.filter(
                Q(claim__claimant=request.user) | Q(claim__item__user=request.user)
            )
            .exclude(
                Q(claim__claimant=request.user)
                & Q(claim__item__blocked_users__user=request.user)
            )
            .select_related(
                "claim", "claim__item", "claim__item__user", "claim__claimant"
            )
            .prefetch_related("claim__item__images", "messages")
            .annotate(
                unread_count=Count(
                    "messages",
                    filter=Q(messages__is_read=False) & ~Q(messages__sender=request.user),
                )
            )
        )

        rows = []
        for conv in conversations:
            other_user = (
                conv.claim.claimant
                if conv.claim.item.user_id == request.user.id
                else conv.claim.item.user
            )
            last_msg = list(conv.messages.all())[-1] if conv.messages.all() else None
            rows.append(
                {
                    "conversation": conv,
                    "other_user": other_user,
                    "last_message": last_msg,
                }
            )

        return render(request, "chat/inbox.html", {"rows": rows})


class ChatRoomView(LoginRequiredMixin, View):
    """Private chat thread between finder and claimant for an accepted claim."""

    def get(self, request, conversation_id):
        conversation, is_finder, is_owner = _get_participant_conversation(
            request, conversation_id
        )
        claim = conversation.claim
        item = claim.item
        return_record = getattr(claim, "return_record", None)

        Message.objects.filter(conversation=conversation, is_read=False).exclude(
            sender=request.user
        ).update(is_read=True)

        chat_messages = conversation.messages.select_related("sender").all()
        can_send = (
            not conversation.is_closed
            and item.status == "active"
            and claim.status == "accepted"
        )
        other_user = claim.claimant if is_finder else item.user
        last_message_id = chat_messages.last().id if chat_messages.exists() else 0

        return render(
            request,
            "chat/room.html",
            {
                "conversation": conversation,
                "claim": claim,
                "item": item,
                "return_record": return_record,
                "chat_messages": chat_messages,
                "form": MessageForm(),
                "is_finder": is_finder,
                "is_owner": is_owner,
                "other_user": other_user,
                "can_send": can_send,
                "last_message_id": last_message_id,
            },
        )

    def post(self, request, conversation_id):
        conversation, _, _ = _get_participant_conversation(request, conversation_id)
        claim = conversation.claim
        item = claim.item

        if conversation.is_closed or item.status != "active" or claim.status != "accepted":
            messages.error(request, "This conversation is closed.")
            return redirect("chat_room_page", conversation_id=conversation.id)

        form = MessageForm(request.POST)
        if form.is_valid():
            msg = form.save(commit=False)
            msg.conversation = conversation
            msg.sender = request.user
            msg.save()
            conversation.save(update_fields=["updated_at"])
        else:
            messages.error(request, "Message cannot be empty.")

        return redirect("chat_room_page", conversation_id=conversation.id)


class PollMessagesView(LoginRequiredMixin, View):
    """Returns new messages since `after` plus live claim/return status."""

    def get(self, request, conversation_id):
        conversation, _, _ = _get_participant_conversation(request, conversation_id)
        try:
            after_id = int(request.GET.get("after", 0))
        except (TypeError, ValueError):
            after_id = 0

        new_qs = (
            conversation.messages.filter(id__gt=after_id)
            .select_related("sender")
            .order_by("created_at", "id")
        )
        new_messages = list(new_qs)

        unread_ids = [
            m.id for m in new_messages if m.sender_id != request.user.id and not m.is_read
        ]
        if unread_ids:
            Message.objects.filter(id__in=unread_ids).update(is_read=True)

        payload = {
            "messages": [_serialize_message(m, request.user) for m in new_messages],
            **_status_payload(conversation),
        }
        return JsonResponse(payload)


class SendMessageView(LoginRequiredMixin, View):
    """AJAX endpoint for sending a chat message without reloading the page."""

    def post(self, request, conversation_id):
        conversation, _, _ = _get_participant_conversation(request, conversation_id)
        claim = conversation.claim
        item = claim.item

        if conversation.is_closed or item.status != "active" or claim.status != "accepted":
            return JsonResponse(
                {"error": "This conversation is closed."}, status=400
            )

        data = request.POST
        if not data and request.content_type == "application/json":
            try:
                data = json.loads(request.body.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                return JsonResponse({"error": "Invalid JSON."}, status=400)

        form = MessageForm(data)
        if not form.is_valid():
            return JsonResponse(
                {"error": form.errors.get("body", ["Invalid message."])[0]},
                status=400,
            )

        msg = form.save(commit=False)
        msg.conversation = conversation
        msg.sender = request.user
        msg.save()
        conversation.save(update_fields=["updated_at"])

        return JsonResponse(
            {"message": _serialize_message(msg, request.user)},
            status=201,
        )
