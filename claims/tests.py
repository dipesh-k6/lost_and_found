from datetime import date
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from chat.models import Conversation
from items.models import Category, Item
from .models import Claim, ItemBlock, ItemReturn

User = get_user_model()


class ClaimsWorkflowTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Electronics")
        self.finder = User.objects.create_user(username="finder", password="pw")
        self.u1 = User.objects.create_user(username="user1", password="pw")
        self.u2 = User.objects.create_user(username="user2", password="pw")
        self.u3 = User.objects.create_user(username="user3", password="pw")
        self.u4 = User.objects.create_user(username="user4", password="pw")

        self.found_item = Item.objects.create(
            user=self.finder,
            title="Black Wallet",
            type="found",
            description="Leather wallet found near bus stop",
            category=self.category,
            district="Kathmandu",
            city="Kathmandu",
            specific_location="Secret bench #4",
            date=date.today(),
        )
        self.lost_item = Item.objects.create(
            user=self.u1,
            title="Blue Umbrella",
            type="lost",
            description="Foldable blue umbrella lost in rain",
            category=self.category,
            district="Lalitpur",
            city="Patan",
            specific_location="Durbar Square gate",
            date=date.today(),
        )

    def _submit_claim(self, user, item, msg="It has my college ID card inside."):
        self.client.force_login(user)
        return self.client.post(
            reverse("submit_claim_page", args=[item.id]),
            {"message": msg},
            follow=True,
        )

    def test_specific_location_hidden_for_non_owner_on_found_item(self):
        res = self.client.get(reverse("item_detail_page", args=[self.found_item.id]))
        self.assertEqual(res.status_code, 200)
        self.assertNotContains(res, "Secret bench #4")
        self.assertContains(res, "Hidden to protect ownership proof")

        # Owner (finder) can still see it
        self.client.force_login(self.finder)
        res_owner = self.client.get(reverse("item_detail_page", args=[self.found_item.id]))
        self.assertContains(res_owner, "Secret bench #4")

        # Lost items keep specific_location public
        res_lost = self.client.get(reverse("item_detail_page", args=[self.lost_item.id]))
        self.assertContains(res_lost, "Durbar Square gate")

    def test_cannot_claim_own_item(self):
        res = self._submit_claim(self.finder, self.found_item)
        self.assertContains(res, "You cannot claim your own item.")
        self.assertEqual(Claim.objects.count(), 0)

    def test_three_ongoing_claim_cap_and_close_frees_slot(self):
        self._submit_claim(self.u1, self.found_item)
        self._submit_claim(self.u2, self.found_item)
        self._submit_claim(self.u3, self.found_item)
        self.assertEqual(Claim.objects.filter(status="pending").count(), 3)

        # 4th user is blocked by the 3-claim cap
        res4 = self._submit_claim(self.u4, self.found_item)
        self.assertContains(
            res4, "More than 3 claims can&#x27;t be made at once. Please try later."
        )
        self.assertEqual(Claim.objects.count(), 3)

        # Finder closes one claim -> 4th user can now claim
        claim1 = Claim.objects.get(claimant=self.u1)
        self.client.force_login(self.finder)
        self.client.post(reverse("close_claim", args=[claim1.id]))
        claim1.refresh_from_db()
        self.assertEqual(claim1.status, "closed")

        self._submit_claim(self.u4, self.found_item)
        self.assertTrue(Claim.objects.filter(claimant=self.u4, status="pending").exists())

    def test_block_and_unblock_user_per_item(self):
        self._submit_claim(self.u1, self.found_item)
        claim = Claim.objects.get(claimant=self.u1)

        # Finder accepts then blocks u1
        self.client.force_login(self.finder)
        self.client.post(reverse("accept_claim", args=[claim.id]))
        conv = Conversation.objects.get(claim=claim)

        self.client.post(reverse("block_claimant", args=[claim.id]))
        claim.refresh_from_db()
        conv.refresh_from_db()
        self.assertEqual(claim.status, "closed")
        self.assertTrue(conv.is_closed)
        self.assertTrue(ItemBlock.objects.filter(item=self.found_item, user=self.u1).exists())

        # u1 can no longer see the item on dashboard, detail page, claim, or chat
        self.client.force_login(self.u1)
        dash = self.client.get(reverse("dashboard_page"))
        self.assertNotContains(dash, "Black Wallet")
        self.assertEqual(
            self.client.get(reverse("item_detail_page", args=[self.found_item.id])).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(reverse("submit_claim_page", args=[self.found_item.id])).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(reverse("chat_room_page", args=[conv.id])).status_code,
            404,
        )

        # Finder unblocks u1 -> u1 can see the item again
        self.client.force_login(self.finder)
        self.client.post(reverse("unblock_user", args=[self.found_item.id, self.u1.id]))
        self.client.force_login(self.u1)
        self.assertEqual(
            self.client.get(reverse("item_detail_page", args=[self.found_item.id])).status_code,
            200,
        )

    def test_dual_return_confirmation_resolves_and_unlocks_reward(self):
        self._submit_claim(self.u1, self.found_item)
        self._submit_claim(self.u2, self.found_item)
        claim1 = Claim.objects.get(claimant=self.u1)
        claim2 = Claim.objects.get(claimant=self.u2)

        self.client.force_login(self.finder)
        self.client.post(reverse("accept_claim", args=[claim1.id]))
        conv1 = Conversation.objects.get(claim=claim1)

        # Reward locked before confirmation
        self.client.force_login(self.u1)
        self.assertEqual(
            self.client.get(reverse("reward_finder_page", args=[claim1.id])).status_code,
            403,
        )

        # Step 1: Finder marks as returned -> item still active
        self.client.force_login(self.finder)
        self.client.post(reverse("confirm_return", args=[claim1.id]))
        self.found_item.refresh_from_db()
        ret = ItemReturn.objects.get(claim=claim1)
        self.assertTrue(ret.finder_confirmed)
        self.assertFalse(ret.owner_confirmed)
        self.assertEqual(self.found_item.status, "active")

        # Step 2: Owner marks as received -> item resolved, competing claim closed, chat closed
        self.client.force_login(self.u1)
        self.client.post(reverse("confirm_return", args=[claim1.id]))
        self.found_item.refresh_from_db()
        claim2.refresh_from_db()
        conv1.refresh_from_db()
        ret.refresh_from_db()

        self.assertEqual(self.found_item.status, "resolved")
        self.assertEqual(ret.status, "confirmed")
        self.assertIsNotNone(ret.returned_at)
        self.assertEqual(claim2.status, "closed")
        self.assertTrue(conv1.is_closed)

        # Item hidden from public dashboard
        dash = self.client.get(reverse("dashboard_page"))
        self.assertNotContains(dash, "Black Wallet")

        # Reward unlocked ONLY for confirmed owner (u1)
        self.assertEqual(
            self.client.get(reverse("reward_finder_page", args=[claim1.id])).status_code,
            200,
        )
        self.client.force_login(self.finder)
        self.assertEqual(
            self.client.get(reverse("reward_finder_page", args=[claim1.id])).status_code,
            403,
        )
        self.client.force_login(self.u2)
        self.assertEqual(
            self.client.get(reverse("reward_finder_page", args=[claim1.id])).status_code,
            403,
        )

    def test_dashboard_splits_active_and_past_claims(self):
        self._submit_claim(self.u1, self.found_item)
        self._submit_claim(self.u2, self.found_item)
        claim1 = Claim.objects.get(claimant=self.u1)
        claim2 = Claim.objects.get(claimant=self.u2)

        self.client.force_login(self.finder)
        self.client.post(reverse("reject_claim", args=[claim2.id]))

        # Finder sees 1 active (claim1) and 1 past (claim2)
        res_finder = self.client.get(reverse("claims_dashboard_page"))
        self.assertEqual(res_finder.status_code, 200)
        self.assertEqual(list(res_finder.context["active_received_claims"]), [claim1])
        self.assertEqual(list(res_finder.context["past_received_claims"]), [claim2])
        self.assertContains(res_finder, "Past Claims (1)")
        self.assertContains(res_finder, 'id="pastReceivedClaims"')

        # u2 sees 0 active and 1 past (claim2)
        self.client.force_login(self.u2)
        res_u2 = self.client.get(reverse("claims_dashboard_page"))
        self.assertEqual(res_u2.status_code, 200)
        self.assertEqual(list(res_u2.context["active_sent_claims"]), [])
        self.assertEqual(list(res_u2.context["past_sent_claims"]), [claim2])
        self.assertContains(res_u2, "Past Claims (1)")
        self.assertContains(res_u2, 'id="pastSentClaims"')
