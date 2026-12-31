from django.conf import settings
from django.db import models
from utility.common_models import DateTimeModel


class Conversation(DateTimeModel):
    """Private chat thread opened once a finder accepts a claim."""

    claim = models.OneToOneField(
        "claims.Claim", on_delete=models.CASCADE, related_name="conversation"
    )
    is_closed = models.BooleanField(default=False)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return f"Chat for {self.claim}"


class Message(DateTimeModel):
    """Individual chat message inside a conversation."""

    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="messages"
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sent_messages"
    )
    body = models.TextField(max_length=1000)
    is_read = models.BooleanField(default=False)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"{self.sender}: {self.body[:30]}"
