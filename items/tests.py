from datetime import date, timedelta
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.messages.storage.fallback import FallbackStorage
from django.test import RequestFactory, TestCase
from django.urls import reverse
from chat.models import Conversation
from claims.models import Claim, ItemBlock
from .matching import find_potential_matches
from .models import Category, CategorySuggestion, Item

User = get_user_model()


class ItemsFeatureTests(TestCase):
    def setUp(self):
        self.cat_elec = Category.objects.create(name="Electronics")
        self.cat_keys = Category.objects.create(name="Keys")
        self.finder = User.objects.create_user(username="finder", password="pw")
        self.owner = User.objects.create_user(username="owner", password="pw")
        self.staff = User.objects.create_superuser(
            username="adminuser", email="a@example.com", password="pw"
        )

        self.found_phone = Item.objects.create(
            user=self.finder,
            title="Black Samsung Phone",
            type="found",
            description="Galaxy phone with cracked corner near bus station",
            category=self.cat_elec,
            district="Kathmandu",
            city="Kathmandu",
            specific_location="Hidden locker 7",
            date=date.today(),
        )
        self.lost_phone = Item.objects.create(
            user=self.owner,
            title="Samsung Galaxy Phone",
            type="lost",
            description="Black phone with cracked corner",
            category=self.cat_elec,
            district="Kathmandu",
            city="Kathmandu",
            specific_location="Near bus stop",
            date=date.today() - timedelta(days=1),
        )
        self.lost_keys = Item.objects.create(
            user=self.owner,
            title="House Keys",
            type="lost",
            description="Brass keys on red lanyard",
            category=self.cat_keys,
            district="Pokhara",
            city="Pokhara",
            date=date.today() - timedelta(days=40),
        )

    def test_matching_algorithm_ranks_and_respects_blocks(self):
        matches = find_potential_matches(self.found_phone, viewer=self.finder)
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["item"], self.lost_phone)
        self.assertGreaterEqual(matches[0]["score"], 80)

        # Owner sees Potential Matches card on their item detail page
        self.client.force_login(self.finder)
        res = self.client.get(reverse("item_detail_page", args=[self.found_phone.id]))
        self.assertContains(res, "Samsung Galaxy Phone")
        self.assertContains(res, "% match")

        # Blocked item is excluded from matches
        ItemBlock.objects.create(
            item=self.lost_phone, user=self.finder, blocked_by=self.owner
        )
        self.assertEqual(find_potential_matches(self.found_phone, viewer=self.finder), [])

    def test_owner_cancel_and_reopen_item_closes_claims(self):
        claim = Claim.objects.create(
            item=self.found_phone,
            claimant=self.owner,
            message="My phone has a cracked top corner.",
            status="accepted",
        )
        conv = Conversation.objects.create(claim=claim)

        # Non-owner gets 404
        self.client.force_login(self.owner)
        self.assertEqual(
            self.client.post(
                reverse("update_item_status", args=[self.found_phone.id]),
                {"status": "cancelled"},
            ).status_code,
            404,
        )

        # Owner cancels -> item cancelled, claim & chat closed
        self.client.force_login(self.finder)
        self.client.post(
            reverse("update_item_status", args=[self.found_phone.id]),
            {"status": "cancelled"},
        )
        self.found_phone.refresh_from_db()
        claim.refresh_from_db()
        conv.refresh_from_db()
        self.assertEqual(self.found_phone.status, "cancelled")
        self.assertEqual(claim.status, "closed")
        self.assertTrue(conv.is_closed)

        # Owner reopens cancelled item
        self.client.post(
            reverse("update_item_status", args=[self.found_phone.id]),
            {"status": "active"},
        )
        self.found_phone.refresh_from_db()
        self.assertEqual(self.found_phone.status, "active")

        # Resolved item cannot be reopened or cancelled
        self.found_phone.status = "resolved"
        self.found_phone.save(update_fields=["status"])
        self.client.post(
            reverse("update_item_status", args=[self.found_phone.id]),
            {"status": "active"},
        )
        self.found_phone.refresh_from_db()
        self.assertEqual(self.found_phone.status, "resolved")

    def test_category_suggestion_submit_and_admin_approve_reject(self):
        self.client.force_login(self.owner)
        # Reject existing category
        res_dup = self.client.post(
            reverse("suggest_category_page"), {"name": "electronics"}
        )
        self.assertContains(res_dup, "already exists")

        # Valid suggestion
        res_ok = self.client.post(
            reverse("suggest_category_page"),
            {"name": "musical instruments", "reason": "For guitars and flutes"},
            follow=True,
        )
        self.assertEqual(res_ok.status_code, 200)
        suggestion = CategorySuggestion.objects.get(name="Musical Instruments")
        self.assertEqual(suggestion.status, "pending")

        # Duplicate pending suggestion rejected
        res_pending = self.client.post(
            reverse("suggest_category_page"), {"name": "Musical Instruments"}
        )
        self.assertContains(res_pending, "already pending admin review")

        # Admin approve creates Category and updates status
        model_admin = admin.site._registry[CategorySuggestion]
        rf = RequestFactory()
        req = rf.post("/admin/items/categorysuggestion/")
        req.user = self.staff
        setattr(req, "session", {})
        setattr(req, "_messages", FallbackStorage(req))

        model_admin.approve_suggestions(
            req, CategorySuggestion.objects.filter(pk=suggestion.pk)
        )
        suggestion.refresh_from_db()
        self.assertEqual(suggestion.status, "approved")
        self.assertEqual(suggestion.reviewed_by, self.staff)
        self.assertTrue(Category.objects.filter(name="Musical Instruments").exists())

        # Admin reject action
        other = CategorySuggestion.objects.create(
            name="Toys", suggested_by=self.owner, status="pending"
        )
        model_admin.reject_suggestions(
            req, CategorySuggestion.objects.filter(pk=other.pk)
        )
        other.refresh_from_db()
        self.assertEqual(other.status, "rejected")

    def test_in_app_staff_review_view_and_actions(self):
        s_approve = CategorySuggestion.objects.create(
            name="Sports Gear", reason="Balls and rackets", suggested_by=self.owner
        )
        s_reject = CategorySuggestion.objects.create(
            name="Misc Junk", suggested_by=self.owner
        )

        # Non-staff cannot access review page or act endpoint
        self.client.force_login(self.owner)
        self.assertEqual(
            self.client.get(reverse("review_category_suggestions_page")).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                reverse("act_category_suggestion", args=[s_approve.id]),
                {"action": "approve"},
            ).status_code,
            403,
        )

        # Staff sees pending count badge and both suggestions
        self.client.force_login(self.staff)
        res = self.client.get(reverse("review_category_suggestions_page"))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.context["pending_suggestions_count"], 2)
        self.assertContains(res, "Sports Gear")
        self.assertContains(res, "Misc Junk")

        # Approve via in-app view creates Category
        self.client.post(
            reverse("act_category_suggestion", args=[s_approve.id]),
            {"action": "approve"},
        )
        s_approve.refresh_from_db()
        self.assertEqual(s_approve.status, "approved")
        self.assertEqual(s_approve.reviewed_by, self.staff)
        self.assertTrue(Category.objects.filter(name="Sports Gear").exists())

        # Reject via in-app view marks rejected
        self.client.post(
            reverse("act_category_suggestion", args=[s_reject.id]),
            {"action": "reject"},
        )
        s_reject.refresh_from_db()
        self.assertEqual(s_reject.status, "rejected")
        self.assertEqual(s_reject.reviewed_by, self.staff)
