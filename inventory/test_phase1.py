from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .business_settings import get_settings
from .models import Business, Membership, Product, Supplier
from .services import receive_stock


class Phase1Tests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("owner")
        self.shop = Business.objects.create(owner=self.user, name="Shop")
        self.rice = Product.objects.create(business=self.shop, name="Rice")
        self.client.force_login(self.user)
        self.today = timezone.localdate()

    def settings_post(self, **changes):
        data = {"currency_symbol": "Rs", "vat_rate": "13", "expiry_far_days": "60",
                "expiry_mid_days": "30", "expiry_near_days": "7"}
        data.update(changes)
        return self.client.post(reverse("business_settings"), data)

    def test_settings_start_with_no_vat_and_save(self):
        self.assertEqual(get_settings(self.shop).vat_rate, 0)
        self.settings_post(pan_vat_number="123456789")
        self.assertEqual(get_settings(self.shop).vat_rate, Decimal("13"))

    def test_bad_settings_are_rejected(self):
        self.assertContains(self.settings_post(expiry_mid_days="70"), "longest to shortest")
        self.assertContains(self.settings_post(vat_rate="130"), "Ensure this value")
        self.assertContains(self.settings_post(pan_vat_number="12"), "9-digit")

    def test_expiry_page_uses_the_warning_tiers(self):
        for days in (-1, 5, 20, 45, 70):
            receive_stock(self.rice, Decimal("1"), Decimal("1"),
                          expiry_date=self.today + timedelta(days=days))
        response = self.client.get(reverse("expiry_list"))
        html = response.content.decode()
        for text in ("Expired", "7 days or less", "30 days or less", "60 days or less"):
            self.assertIn(text, html)
        self.assertEqual(len(response.context["batches"]), 4)

    def test_batch_details_and_date_check(self):
        url = reverse("receive_stock")
        base = {"product": self.rice.pk, "quantity": "5", "unit_cost": "9",
                "batch_number": "B-17", "manufactured_on": self.today - timedelta(days=10)}
        self.client.post(url, base)
        self.assertEqual(self.rice.batches.get().batch_number, "B-17")
        bad = dict(base, manufactured_on=self.today + timedelta(days=1))
        self.assertContains(self.client.post(url, bad), "future")

    def test_margin_and_supplier_profile(self):
        self.rice.purchase_price, self.rice.selling_price = Decimal("100"), Decimal("150")
        self.assertEqual(self.rice.margin_percent, Decimal("33.3"))
        self.assertIsNone(Product(name="x").margin_percent)
        response = self.client.post(reverse("supplier_add"), {"name": "T", "pan_vat": "12", "min_order_qty": "0"})
        self.assertContains(response, "9-digit")
        self.client.post(reverse("supplier_add"), {"name": "T", "pan_vat": "123456789",
                                                  "address": "Pokhara", "min_order_qty": "10"})
        self.assertEqual(Supplier.objects.get().min_order_qty, 10)

    def test_staff_cannot_open_settings(self):
        sam = User.objects.create_user("sam")
        Membership.objects.create(user=sam, business=self.shop)
        self.client.force_login(sam)
        self.assertEqual(self.client.get(reverse("business_settings")).status_code, 403)