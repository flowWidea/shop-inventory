from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from .models import Business, PurchaseOrder
from .recommend import suggestions


class SuggestionTests(TestCase):
    def setUp(self):
        call_command("seed_demo", stdout=StringIO())
        user = User.objects.get(username="demo")
        self.shop = user.business
        self.client.force_login(user)

    def open_orders(self):
        # The demo data already has one overdue order, so count only new ones.
        return PurchaseOrder.objects.filter(
            status="ORDERED", expected_date__gte=timezone.localdate()
        )

    def test_reliable_supplier_beats_cheap_and_fast(self):
        groups, _ = suggestions(self.shop)
        self.assertEqual([g["supplier"].name for g in groups.values()], ["Reliable Suppliers"])
        self.assertContains(self.client.get(reverse("suggestions")), "Create order")

    def test_one_click_creates_one_order(self):
        supplier = next(iter(suggestions(self.shop)[0]))
        for _ in range(2):
            self.client.post(reverse("suggestions"), {"supplier": supplier})
        self.assertEqual(self.open_orders().count(), 1)

    def test_bad_or_other_shop_request_creates_nothing(self):
        supplier = next(iter(suggestions(self.shop)[0]))
        self.client.post(reverse("suggestions"), {"supplier": "abc"})
        other = User.objects.create_user("new")
        Business.objects.create(owner=other, name="New")
        self.client.force_login(other)
        self.client.post(reverse("suggestions"), {"supplier": supplier})
        self.assertEqual(self.open_orders().count(), 0)