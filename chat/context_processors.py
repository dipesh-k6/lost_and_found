from django.db.models import Q
from claims.models import Claim
from .models import Message


def unread_counts(request):
    if not request.user.is_authenticated:
        return {"unread_messages_count": 0, "pending_claims_count": 0}

    unread_messages_count = (
        Message.objects.filter(
            Q(conversation__claim__claimant=request.user)
            | Q(conversation__claim__item__user=request.user),
            is_read=False,
        )
        .exclude(sender=request.user)
        .count()
    )
    pending_claims_count = Claim.objects.filter(
        item__user=request.user,
        status="pending",
    ).count()

    return {
        "unread_messages_count": unread_messages_count,
        "pending_claims_count": pending_claims_count,
    }
