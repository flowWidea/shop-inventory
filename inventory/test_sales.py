import threading
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.db import connections
from django.test import TestCase, TransactionTestCase, skipUnlessDBFeature
from django.urls import reverse
from django.utils import timezone

from .models import Business, Product, SalesRecord, StockMovement
from .services import receive_stock, record_sale


def make_shop(username="ram"):
    user = User.objects.create_user(username)
    shop = Business.objects.create(owner=user, name=f"{username} shop")
    return user, Product.objects.create(business=shop, name="Rice")


class SaleTests(TestCase):
    def setUp(self):
        self.user, self.rice = make_shop()
        self.today = timezone.localdate()
        self.client.force_login(self.user)

    def receive(self, quantity, days=None):
        expiry = None if days is None else self.today + timedelta(days=days)
        return receive_stock(
            self.rice, Decimal(quantity), Decimal("50"), expiry_date=expiry
        )

    def sell(self, quantity):
        return record_sale(self.rice, Decimal(quantity), Decimal("100"))

    def sale_data(self, product, quantity, price):
        return {
            "form-TOTAL_FORMS": "1", "form-INITIAL_FORMS": "0",
            "form-MIN_NUM_FORMS": "0", "form-MAX_NUM_FORMS": "1000",
            "form-0-product": product.pk, "form-0-quantity": quantity,
            "form-0-unit_price": price, "payment_method": "CASH",
        }

    def test_earliest_expiry_is_sold_first(self):
        no_expiry = self.receive("10")
        later = self.receive("10", days=60)
        sooner = self.receive("10", days=5)
        sale = self.sell("15")
        for batch in (no_expiry, later, sooner):
            batch.refresh_from_db()
        self.assertEqual(sooner.quantity, 0)
        self.assertEqual(later.quantity, 5)
        self.assertEqual(no_expiry.quantity, 10)
        self.assertEqual(sum(m.quantity for m in sale.movements.all()), -15)

    def test_expired_stock_is_never_sold(self):
        self.receive("10", days=-1)
        with self.assertRaises(ValueError):
            self.sell("1")

    def test_overselling_saves_nothing(self):
        batch = self.receive("10")
        with self.assertRaises(ValueError):
            self.sell("11")
        batch.refresh_from_db()
        self.assertEqual(batch.quantity, 10)
        self.assertEqual(SalesRecord.objects.count(), 0)
        self.assertEqual(StockMovement.objects.count(), 1)

    def test_form_records_sale(self):
        self.receive("10")
        response = self.client.post(
            reverse("sale_new"),
            self.sale_data(self.rice, "4", "100"),
            follow=True,
        )
        self.assertContains(response, "Sale S-00001 recorded")

    def test_form_shows_stock_error(self):
        response = self.client.post(
            reverse("sale_new"),
            self.sale_data(self.rice, "4", "100"),
        )
        self.assertContains(response, "Not enough stock")

    def test_cannot_sell_another_shops_product(self):
        _, other_rice = make_shop("sita")
        receive_stock(other_rice, Decimal("10"), Decimal("50"))
        self.client.post(
            reverse("sale_new"),
            self.sale_data(other_rice, "1", "1"),
        )
        self.assertEqual(SalesRecord.objects.count(), 0)

    def test_sales_page_hides_other_shops(self):
        _, other_rice = make_shop("sita")
        receive_stock(other_rice, Decimal("10"), Decimal("50"))
        record_sale(other_rice, Decimal("1"), Decimal("1"))
        response = self.client.get(reverse("sales_list"))
        self.assertEqual(len(response.context["sales"]), 0)


@skipUnlessDBFeature("has_select_for_update")
class ConcurrentSaleTests(TransactionTestCase):
    """Runs on PostgreSQL only. SQLite cannot lock rows."""

    def test_two_sales_cannot_oversell(self):
        _, rice = make_shop()
        receive_stock(rice, Decimal("10"), Decimal("50"))
        start = threading.Barrier(2)
        results = []

        def sell():
            try:
                start.wait()
                record_sale(rice, Decimal("7"), Decimal("100"))
                results.append("sold")
            except ValueError:
                results.append("refused")
            finally:
                connections.close_all()

        threads = [threading.Thread(target=sell) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual(sorted(results), ["refused", "sold"])
        self.assertEqual(rice.batches.get().quantity, 3)