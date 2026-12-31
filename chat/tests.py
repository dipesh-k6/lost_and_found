import json
from datetime import date
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from claims.models import Claim
from items.models import Category, Item
from .models import Conversation, Message

User = get_user_model()


class ChatTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Keys")
        self.finder = User.objects.create_user(username="finder", password="pw")
        self.claimant = User.objects.create_user(username="owner", password="pw")
        self.stranger = User.objects.create_user(username="stranger", password="pw")
        self.item = Item.objects.create(
            user=self.finder,
            title="Car Keychain",
            type="found",
            description="Silver keychain with Toyota key",
            category=self.category,
            district="Kathmandu",
            city="Kathmandu",
            date=date.today(),
        )
        self.claim = Claim.objects.create(
            item=self.item,
            claimant=self.claimant,
            message="Has a tiny scratch and a red tag.",
            status="accepted",
        )
        self.conv = Conversation.objects.create(claim=self.claim)

    def test_non_participant_cannot_access_chat(self):
        self.client.force_login(self.stranger)
        self.assertEqual(
            self.client.get(reverse("chat_room_page", args=[self.conv.id])).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse("chat_poll_messages", args=[self.conv.id])).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                reverse("chat_send_message", args=[self.conv.id]),
                data=json.dumps({"body": "Sneaking in"}),
                content_type="application/json",
            ).status_code,
            403,
        )

    def test_send_poll_and_unread_count(self):
        # Claimant sends message via AJAX JSON endpoint
        self.client.force_login(self.claimant)
        res = self.client.post(
            reverse("chat_send_message", args=[self.conv.id]),
            data=json.dumps({"body": "Hello, that's my key!"}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 201)
        msg_id = res.json()["message"]["id"]

        # Finder sees unread badge = 1 on dashboard and receives message via polling
        self.client.force_login(self.finder)
        dash = self.client.get(reverse("dashboard_page"))
        self.assertEqual(dash.context["unread_messages_count"], 1)

        poll = self.client.get(reverse("chat_poll_messages", args=[self.conv.id]), {"after": 0})
        self.assertEqual(poll.status_code, 200)
        data = poll.json()
        self.assertEqual(len(data["messages"]), 1)
        self.assertEqual(data["messages"][0]["body"], "Hello, that's my key!")
        self.assertFalse(data["messages"][0]["is_mine"])

        # Polling again with after=msg_id returns empty and unread count is now 0
        poll2 = self.client.get(
            reverse("chat_poll_messages", args=[self.conv.id]), {"after": msg_id}
        )
        self.assertEqual(len(poll2.json()["messages"]), 0)
        self.assertFalse(Message.objects.get(id=msg_id).is_read is False)

    def test_cannot_send_when_conversation_closed(self):
        self.conv.is_closed = True
        self.conv.save(update_fields=["is_closed"])

        self.client.force_login(self.claimant)
        res = self.client.post(
            reverse("chat_send_message", args=[self.conv.id]),
            data=json.dumps({"body": "Trying after close"}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertEqual(Message.objects.count(), 0)
