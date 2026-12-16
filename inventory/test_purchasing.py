from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    Business,
    Product,
    PurchaseOrder,
    StockBatch,
    Supplier,
    SupplierProduct,
)
from .purchasing import cancel_order, create_order, receive_order


class PurchasingTests(TestCase):
    def setUp(self):
        user = User.objects.create_user("ram")
        self.shop = Business.objects.create(owner=user, name="Ram Kirana")
        self.rice = Product.objects.create(business=self.shop, name="Rice")
        self.supplier = Supplier.objects.create(business=self.shop, name="Traders")
        SupplierProduct.objects.create(
            supplier=self.supplier, product=self.rice, price=90, lead_time_days=5
        )
        self.client.force_login(user)

    def make_order(self):
        return create_order(
            self.shop, self.supplier, [(self.rice, Decimal("50"), Decimal("90"))]
        )

    def order_data(self, **changes):
        data = {
            "supplier": self.supplier.pk,
            "form-TOTAL_FORMS": "5",
            "form-INITIAL_FORMS": "0",
            "form-0-product": self.rice.pk,
            "form-0-quantity": "50",
        }
        data.update(changes)
        return data

    def test_form_uses_saved_price_and_lead_time(self):
        self.client.post(reverse("order_create"), self.order_data())
        order = PurchaseOrder.objects.get()
        self.assertEqual(order.items.get().unit_cost, Decimal("90"))
        self.assertEqual(
            order.expected_date, timezone.localdate() + timedelta(days=5)
        )

    def test_same_product_twice_is_rejected(self):
        data = self.order_data(
            **{"form-1-product": self.rice.pk, "form-1-quantity": "1"}
        )
        response = self.client.post(reverse("order_create"), data)
        self.assertContains(response, "listed twice")
        self.assertEqual(PurchaseOrder.objects.count(), 0)

    def test_receiving_adds_stock_once(self):
        order = self.make_order()
        item = order.items.get()
        received = {item.pk: (Decimal("40"), None)}
        receive_order(order, received)
        with self.assertRaises(ValueError):
            receive_order(order, received)
        self.assertEqual(StockBatch.objects.get().quantity, 40)
        item.refresh_from_db()
        self.assertEqual(item.quantity_received, 40)

    def test_receive_from_order_page(self):
        order = self.make_order()
        item = order.items.get()
        self.client.post(
            reverse("order_detail", args=[order.pk]),
            {f"{item.pk}-quantity": "50"},
        )
        order.refresh_from_db()
        self.assertEqual(order.status, PurchaseOrder.Status.RECEIVED)

    def test_cancelled_order_cannot_be_received(self):
        order = self.make_order()
        cancel_order(order)
        with self.assertRaises(ValueError):
            receive_order(order, {order.items.get().pk: (Decimal("1"), None)})
        self.assertEqual(StockBatch.objects.count(), 0)

    def test_other_shop_cannot_see_order_or_supplier(self):
        order = self.make_order()
        sita = User.objects.create_user("sita")
        Business.objects.create(owner=sita, name="Sita Pharmacy")
        self.client.force_login(sita)
        for name, pk in [
            ("order_detail", order.pk),
            ("supplier_detail", self.supplier.pk),
        ]:
            response = self.client.get(reverse(name, args=[pk]))
            self.assertEqual(response.status_code, 404)

    def test_pages_load(self):
        order = self.make_order()
        for url in [
            reverse("supplier_list"),
            reverse("supplier_add"),
            reverse("supplier_detail", args=[self.supplier.pk]),
            reverse("order_list"),
            reverse("order_create"),
            reverse("order_detail", args=[order.pk]),
        ]:
            self.assertEqual(self.client.get(url).status_code, 200, url)