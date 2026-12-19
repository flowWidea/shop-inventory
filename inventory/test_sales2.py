from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .business_settings import get_settings
from .forecasting import daily_demand
from .models import Business, Membership, Product, Sale, StockMovement
from .sales_service import cancel_sale, create_sale
from .services import receive_stock


class SaleTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("owner")
        self.shop = Business.objects.create(owner=self.user, name="Shop")
        self.rice = Product.objects.create(business=self.shop, name="Rice")
        self.oil = Product.objects.create(business=self.shop, name="Oil")
        self.batch = receive_stock(self.rice, Decimal("50"), Decimal("80"))
        self.oil_batch = receive_stock(self.oil, Decimal("10"), Decimal("150"))
        settings = get_settings(self.shop)
        settings.vat_rate = Decimal("13")
        settings.save()
        self.client.force_login(self.user)

    def sell(self, **changes):
        lines = [(self.rice, Decimal("10"), Decimal("100")), (self.oil, Decimal("2"), Decimal("200"))]
        return create_sale(self.shop, self.user, changes.get("lines", lines),
                           changes.get("discount", Decimal("100")))

    def test_totals_vat_stock_and_numbers(self):
        sale = self.sell()
        self.assertEqual((sale.subtotal, sale.vat_amount, sale.total),
                         (Decimal("1400.00"), Decimal("169.00"), Decimal("1469.00")))
        self.batch.refresh_from_db()
        self.assertEqual(self.batch.quantity, 40)
        self.assertEqual(sale.number, "S-00001")
        self.assertEqual(self.sell(lines=[(self.rice, Decimal("1"), Decimal("100"))], discount=Decimal("0")).number, "S-00002")

    def test_one_short_line_cancels_the_whole_sale(self):
        with self.assertRaisesMessage(ValueError, "Oil"):
            self.sell(lines=[(self.rice, Decimal("5"), Decimal("100")), (self.oil, Decimal("11"), Decimal("200"))])
        self.batch.refresh_from_db()
        self.assertEqual((self.batch.quantity, Sale.objects.count()), (50, 0))

    def test_bad_input_is_rejected(self):
        with self.assertRaises(ValueError):
            self.sell(discount=Decimal("5000"))
        with self.assertRaises(ValueError):
            self.sell(lines=[(self.rice, Decimal("1"), Decimal("1")), (self.rice, Decimal("1"), Decimal("1"))])
        self.assertEqual(Sale.objects.count(), 0)

    def test_cancel_returns_stock_once_and_hides_demand(self):
        sale = self.sell()
        cancel_sale(sale, self.user)
        self.batch.refresh_from_db()
        self.assertEqual(self.batch.quantity, 50)
        self.assertEqual(StockMovement.objects.filter(kind="RETURN").count(), 2)
        with self.assertRaises(ValueError):
            cancel_sale(sale, self.user)
        self.assertEqual(sum(daily_demand(self.rice)), 0)

    def test_pos_page_receipt_pdf_and_permissions(self):
        data = {"form-TOTAL_FORMS": "5", "form-INITIAL_FORMS": "0", "payment_method": "CASH",
                "form-0-product": self.rice.pk, "form-0-quantity": "2", "form-0-unit_price": "100"}
        response = self.client.post(reverse("sale_new"), data, follow=True)
        self.assertContains(response, "VAT (13%)")
        sale = Sale.objects.get()
        self.assertTrue(self.client.get(reverse("sale_receipt_pdf", args=[sale.pk])).content.startswith(b"%PDF"))
        self.assertContains(self.client.get(reverse("sales_list")), "S-00001")
        cashier = User.objects.create_user("cashier")
        Membership.objects.create(user=cashier, business=self.shop)
        self.client.force_login(cashier)
        self.assertEqual(self.client.get(reverse("sale_receipt", args=[sale.pk])).status_code, 200)
        self.assertEqual(self.client.post(reverse("sale_cancel", args=[sale.pk])).status_code, 403)
        other = User.objects.create_user("other")
        Business.objects.create(owner=other, name="Other")
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse("sale_receipt", args=[sale.pk])).status_code, 404)

    def test_missing_price_is_explained(self):
        data = {"form-TOTAL_FORMS": "5", "form-INITIAL_FORMS": "0", "payment_method": "CASH",
                "form-0-product": self.rice.pk, "form-0-quantity": "2"}
        self.assertContains(self.client.post(reverse("sale_new"), data), "Enter a price for Rice")