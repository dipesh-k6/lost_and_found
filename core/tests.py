from datetime import date, timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from items.models import Category, Item

User = get_user_model()


class DashboardFilterTests(TestCase):
    def setUp(self):
        self.cat_wallet = Category.objects.create(name="Wallets")
        self.cat_books = Category.objects.create(name="Books")
        self.user = User.objects.create_user(username="alice", password="pw")

        self.found_item = Item.objects.create(
            user=self.user,
            title="Brown Leather Wallet",
            type="found",
            description="Found outside cafe",
            category=self.cat_wallet,
            district="Kathmandu",
            city="Thamel",
            specific_location="SecretCounter99",
            date=date.today(),
        )
        self.lost_item = Item.objects.create(
            user=self.user,
            title="Physics Textbook",
            type="lost",
            description="Lost in library",
            category=self.cat_books,
            district="Lalitpur",
            city="Patan",
            specific_location="ThirdFloorDesk",
            date=date.today() - timedelta(days=10),
        )

    def test_filters_by_type_category_district_and_date(self):
        url = reverse("dashboard_page")

        r_type = self.client.get(url, {"type": "found"})
        self.assertContains(r_type, "Brown Leather Wallet")
        self.assertNotContains(r_type, "Physics Textbook")

        r_cat = self.client.get(url, {"category": self.cat_books.id})
        self.assertContains(r_cat, "Physics Textbook")
        self.assertNotContains(r_cat, "Brown Leather Wallet")

        r_dist = self.client.get(url, {"district": "Kathmandu"})
        self.assertContains(r_dist, "Brown Leather Wallet")
        self.assertNotContains(r_dist, "Physics Textbook")

        r_date = self.client.get(
            url, {"date_from": (date.today() - timedelta(days=2)).isoformat()}
        )
        self.assertContains(r_date, "Brown Leather Wallet")
        self.assertNotContains(r_date, "Physics Textbook")

    def test_search_does_not_probe_hidden_found_specific_location(self):
        url = reverse("dashboard_page")
        r_found = self.client.get(url, {"q": "SecretCounter99"})
        self.assertNotContains(r_found, "Brown Leather Wallet")

        r_lost = self.client.get(url, {"q": "ThirdFloorDesk"})
        self.assertContains(r_lost, "Physics Textbook")
