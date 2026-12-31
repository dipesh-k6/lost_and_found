from django.conf import settings
from django.db import models
from django.db.models import Q
from items.models import Item
from utility.common_models import DateTimeModel


class Claim(DateTimeModel):
    """Proof-of-ownership claim submitted by a user on a found item."""

    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("accepted", "Accepted"),
        ("rejected", "Rejected"),
        ("closed", "Closed"),
    ]
    ONGOING_STATUSES = ("pending", "accepted")
    MAX_ONGOING_PER_ITEM = 3

    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="claims")
    claimant = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="claims"
    )
    message = models.TextField(max_length=500)
    proof_image = models.ImageField(
        upload_to="claim_proofs/", blank=True, null=True
    )
    status = models.CharField(
        max_length=12, choices=STATUS_CHOICES, default="pending"
    )

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["item", "claimant"],
                condition=Q(status__in=["pending", "accepted"]),
                name="unique_active_claim_per_user_item",
            )
        ]

    def __str__(self):
        return f"{self.claimant} -> {self.item} ({self.status})"


class ItemReturn(DateTimeModel):
    """Dual-confirmation record for returning a found item to its owner."""

    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("confirmed", "Confirmed"),
    ]

    claim = models.OneToOneField(
        Claim, on_delete=models.CASCADE, related_name="return_record"
    )
    finder_confirmed = models.BooleanField(default=False)
    owner_confirmed = models.BooleanField(default=False)
    status = models.CharField(
        max_length=12, choices=STATUS_CHOICES, default="pending"
    )
    returned_at = models.DateTimeField(blank=True, null=True)

    def __str__(self):
        return f"Return for {self.claim.item} ({self.status})"


class ItemBlock(DateTimeModel):
    """Blocks a specific user from viewing or claiming a specific item."""

    item = models.ForeignKey(
        Item, on_delete=models.CASCADE, related_name="blocked_users"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="blocked_items"
    )
    blocked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="issued_item_blocks",
    )

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["item", "user"],
                name="unique_block_per_user_item",
            )
        ]

    def __str__(self):
        return f"{self.user} blocked on {self.item}"
