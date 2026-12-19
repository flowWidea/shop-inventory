from .business_settings import get_settings
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Business, Product, StockBatch, StockMovement, Supplier
from .services import receive_stock


class StockTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.user = User.objects.create_user("ram")
        self.shop = Business.objects.create(owner=self.user, name="Ram Kirana")
        self.rice = Product.objects.create(
            business=self.shop, name="Rice", reorder_level=20
        )
        other = Business.objects.create(
            owner=User.objects.create_user("sita"), name="Sita Pharmacy"
        )
        self.other_product = Product.objects.create(business=other, name="Syrup")
        self.other_supplier = Supplier.objects.create(business=other, name="Other Co")
        self.client.force_login(self.user)

    def receive(self, days=None, quantity="10"):
        expiry = None if days is None else self.today + timedelta(days=days)
        return receive_stock(
            self.rice, Decimal(quantity), Decimal("50"), expiry_date=expiry
        )

    def test_receiving_creates_batch_and_movement(self):
        batch = self.receive()
        movement = StockMovement.objects.get()
        self.assertEqual(movement.batch, batch)
        self.assertEqual(movement.quantity, Decimal("10"))

    def test_zero_quantity_saves_nothing(self):
        with self.assertRaises(ValueError):
            self.receive(quantity="0")
        self.assertEqual(StockBatch.objects.count(), 0)

    def test_other_shops_supplier_is_rejected(self):
        with self.assertRaises(ValueError):
            receive_stock(
                self.rice, Decimal("1"), Decimal("1"), supplier=self.other_supplier
            )

    def test_form_rejects_other_shops_product(self):
        response = self.client.post(
            reverse("receive_stock"),
            {"product": self.other_product.pk, "quantity": "5", "unit_cost": "10"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(StockBatch.objects.count(), 0)

    def test_form_rejects_past_expiry(self):
        response = self.client.post(
            reverse("receive_stock"),
            {
                "product": self.rice.pk,
                "quantity": "5",
                "unit_cost": "10",
                "expiry_date": self.today - timedelta(days=1),
            },
        )
        self.assertContains(response, "already expired")

    def test_valid_form_adds_stock(self):
        response = self.client.post(
            reverse("receive_stock"),
            {"product": self.rice.pk, "quantity": "25", "unit_cost": "90"},
            follow=True,
        )
        self.assertContains(response, "Added 25")
        self.assertEqual(response.context["products"][0].stock, Decimal("25"))

    def test_expired_stock_is_not_counted(self):
        self.receive(days=-1)
        self.receive(days=60, quantity="30")
        response = self.client.get(reverse("product_list"))
        self.assertEqual(response.context["products"][0].stock, Decimal("30"))

    def test_expiry_page_uses_configured_window(self):
        days = get_settings(self.shop).expiry_far_days

        expired = self.receive(days=-1)
        edge = self.receive(days=days)
        self.receive(days=days + 1)
        self.receive()

        response = self.client.get(reverse("expiry_list"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            list(response.context["batches"]),
            [expired, edge],
        )