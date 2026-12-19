from datetime import timedelta
from decimal import Decimal
from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .business_settings import get_settings
from .models import (Business, GoodsReceipt, Membership, Notification, Product,
                     PurchaseOrder, StockBatch, Supplier)
from .purchasing import cancel_order, close_order, create_order, receive_order
from .recommend import stocked_products
from .reliability import supplier_score
from .services import receive_stock


class DeliveryTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("owner")
        self.shop = Business.objects.create(owner=self.user, name="Shop")
        self.rice = Product.objects.create(business=self.shop, name="Rice")
        self.supplier = Supplier.objects.create(business=self.shop, name="Traders")
        self.order = create_order(self.shop, self.supplier, [(self.rice, Decimal("100"), Decimal("9"))])
        self.item = self.order.items.get()
        self.client.force_login(self.user)

    def deliver(self, good, damaged=0):
        receive_order(self.order, {self.item.pk: (Decimal(good), None, Decimal(damaged), "B1")}, self.user)
        self.order.refresh_from_db()
        self.item.refresh_from_db()

    def test_two_deliveries_finish_the_order(self):
        self.deliver("60", "5")
        self.assertEqual((self.order.status, self.item.quantity_received), ("ORDERED", 60))
        self.assertEqual(StockBatch.objects.get().batch_number, "B1")
        with self.assertRaisesMessage(ValueError, "only 40"):
            self.deliver("41")
        self.deliver("40")
        self.assertEqual((self.order.status, self.order.receipts.count()), ("RECEIVED", 2))
        self.assertEqual(self.rice.batches.count(), 2)

    def test_damaged_goods_lower_the_quality_score(self):
        self.deliver("60", "20")
        close_order(self.order)
        self.assertEqual(supplier_score(self.supplier)["quality"], 75)

    def test_stock_on_order_shrinks_as_goods_arrive(self):
        self.deliver("60")
        product = next(p for p in stocked_products(self.shop) if p.pk == self.rice.pk)
        self.assertEqual(product.stock, 60)
        self.assertEqual(self.item.quantity_ordered - self.item.quantity_received, 40)

    def test_close_and_cancel_rules(self):
        with self.assertRaises(ValueError):
            close_order(self.order)
        self.deliver("10")
        with self.assertRaises(ValueError):
            cancel_order(self.order)
        close_order(self.order)
        with self.assertRaises(ValueError):
            close_order(self.order)

    def test_order_page_records_a_partial_delivery(self):
        data = {f"{self.item.pk}-quantity": "30", f"{self.item.pk}-damaged": "2",
                f"{self.item.pk}-batch_number": "X9"}
        response = self.client.post(reverse("order_detail", args=[self.order.pk]), data, follow=True)
        self.assertContains(response, "damaged 2")
        self.assertContains(response, "Close order with what arrived")
        self.client.post(reverse("order_close", args=[self.order.pk]))
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "RECEIVED")


class NotificationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("owner")
        self.shop = Business.objects.create(owner=self.user, name="Shop")
        self.rice = Product.objects.create(business=self.shop, name="Rice", reorder_level=20)
        receive_stock(self.rice, Decimal("5"), Decimal("1"),
                      expiry_date=timezone.localdate() + timedelta(days=3))
        self.client.force_login(self.user)

    def test_no_duplicates_and_retry_is_safe(self):
        call_command("check_alerts", stdout=StringIO())
        first = Notification.objects.count()
        self.assertGreaterEqual(first, 2)  # low stock and expiry
        call_command("check_alerts", stdout=StringIO())
        self.assertEqual(Notification.objects.count(), first)

    def test_preferences_turn_kinds_off(self):
        config = get_settings(self.shop)
        config.notify_low_stock = config.notify_risk = config.notify_overdue = False
        config.save()
        call_command("check_alerts", stdout=StringIO())
        self.assertEqual({n.kind for n in Notification.objects.all()}, {"expiry"})

    def test_read_state_and_isolation(self):
        self.client.post(reverse("notifications"), {"action": "check"})
        note = Notification.objects.first()
        self.client.post(reverse("notifications"), {"action": "read", "id": note.pk})
        note.refresh_from_db()
        self.assertIsNotNone(note.read_at)
        other = User.objects.create_user("other")
        Business.objects.create(owner=other, name="Other")
        self.client.force_login(other)
        self.assertNotContains(self.client.get(reverse("notifications")), "Rice")
        self.client.post(reverse("notifications"), {"action": "all"})
        self.assertGreaterEqual(Notification.objects.filter(read_at=None).count(), 1)

    def test_staff_cannot_open_notifications(self):
        sam = User.objects.create_user("sam")
        Membership.objects.create(user=sam, business=self.shop)
        self.client.force_login(sam)
        self.assertEqual(self.client.get(reverse("notifications")).status_code, 403)