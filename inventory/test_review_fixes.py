from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Business, Product, Supplier
from .services import receive_stock, write_off


class NewFeatureTests(TestCase):
    def setUp(self):
        user = User.objects.create_user("ram")
        shop = Business.objects.create(owner=user, name="Ram Kirana")
        self.rice = Product.objects.create(business=shop, name="Rice")
        self.supplier = Supplier.objects.create(business=shop, name="Traders")
        self.batch = receive_stock(
            self.rice,
            Decimal("10"),
            Decimal("50"),
            expiry_date=timezone.localdate() + timedelta(days=3),
        )
        self.client.force_login(user)

    def test_new_pages_load(self):
        for url in [
            reverse("dashboard"),
            reverse("write_off"),
            reverse("supplier_detail", args=[self.supplier.pk]),
        ]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_expiring_row_links_to_write_off(self):
        response = self.client.get(reverse("expiry_list"))
        self.assertContains(response, f"?batch={self.batch.pk}")

    def test_write_off_reduces_stock(self):
        write_off(self.batch, Decimal("4"), "ADJUST", "Torn bag")
        self.batch.refresh_from_db()
        self.assertEqual(self.batch.quantity, 6)

    def test_unexpired_batch_cannot_be_written_off_as_expired(self):
        with self.assertRaises(ValueError):
            write_off(self.batch, Decimal("1"), "EXPIRED")