"""Final checks: dashboard figures, the whole business workflow through the web pages,
and a smoke test that every page opens."""
import json
from datetime import timedelta
from decimal import Decimal
from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import urls as app_urls
from .business_settings import get_settings
from .finance import sales_profit
from .models import (Business, Notification, Product, PurchaseOrder, Sale, StockBatch,
                     Supplier)
from .report_ai import month_facts
from .sales_service import create_sale
from .services import receive_stock


def stock_of(product):
    return sum(b.quantity for b in StockBatch.objects.filter(product=product))


@override_settings(GEMINI_API_KEY="")
class WorkflowTests(TestCase):
    """Register, stock, sell, get alerted, order, receive, report: all through the web pages."""

    def formset(self, prefix="form", **rows):
        data = {f"{prefix}-TOTAL_FORMS": "5", f"{prefix}-INITIAL_FORMS": "0"}
        data.update(rows)
        return data

    def test_full_business_story(self):
        c, today = self.client, timezone.localdate()
        # 1. Register a business
        response = c.post(reverse("signup"), {
            "username": "gita", "shop_name": "Gita Hardware", "phone": "9812345678",
            "password1": "Lakeside-shop-482", "password2": "Lakeside-shop-482"}, follow=True)
        self.assertContains(response, "Gita Hardware")
        shop = User.objects.get(username="gita").business
        config = get_settings(shop)
        config.vat_rate = Decimal("13")
        config.save()

        # 2. Add a product and a supplier with a price
        c.post(reverse("product_add"), {"name": "Rice", "unit": "kg", "reorder_level": "20",
                                        "purchase_price": "80", "selling_price": "100"})
        rice = Product.objects.get(name="Rice")
        response = c.post(reverse("supplier_add"), {"name": "Traders", "pan_vat": "123456789",
                                                    "min_order_qty": "0"}, follow=True)
        supplier = Supplier.objects.get(name="Traders")
        c.post(reverse("supplier_detail", args=[supplier.pk]),
               {"product": rice.pk, "price": "82", "lead_time_days": "3"})

        # 3. Opening stock with a batch number and expiry
        c.post(reverse("receive_stock"), {
            "product": rice.pk, "supplier": supplier.pk, "quantity": "50", "unit_cost": "80",
            "batch_number": "B1", "expiry_date": today + timedelta(days=90)})
        self.assertEqual(stock_of(rice), 50)

        # 4. Sell: stock falls, VAT applies, receipt opens
        sale_rows = lambda qty: self.formset(payment_method="CASH", **{
            "form-0-product": rice.pk, "form-0-quantity": qty})
        first = c.post(reverse("sale_new"), sale_rows("10"), follow=True)
        sale = Sale.objects.get()
        self.assertEqual((sale.subtotal, sale.vat_amount, sale.total),
                         (Decimal("1000.00"), Decimal("130.00"), Decimal("1130.00")))
        self.assertContains(first, "S-00001")
        self.assertTrue(c.get(reverse("sale_receipt_pdf", args=[sale.pk])).content.startswith(b"%PDF"))
        c.post(reverse("sale_new"), sale_rows("25"))
        self.assertEqual(stock_of(rice), 15)
        self.assertContains(c.post(reverse("sale_new"), sale_rows("99")), "Not enough stock")
        self.assertEqual(stock_of(rice), 15)  # a refused sale changes nothing

        # 5. Low stock raises a notification
        call_command("check_alerts", stdout=StringIO())
        self.assertTrue(Notification.objects.filter(business=shop, kind="low_stock").exists())
        self.assertContains(c.get(reverse("notifications")), "Low stock: Rice")

        # 6. Order from the supplier, receive in two parts with damaged goods
        c.post(reverse("order_create"), self.formset(
            supplier=supplier.pk, **{"form-0-product": rice.pk, "form-0-quantity": "100"}))
        order = PurchaseOrder.objects.get()
        item = order.items.get()
        self.assertEqual(item.unit_cost, Decimal("82.00"))
        c.post(reverse("order_detail", args=[order.pk]), {
            f"{item.pk}-quantity": "60", f"{item.pk}-damaged": "5", f"{item.pk}-batch_number": "B2"})
        self.assertEqual(stock_of(rice), 75)  # only good items enter stock
        order.refresh_from_db()
        self.assertEqual(order.status, "ORDERED")
        c.post(reverse("order_close", args=[order.pk]))
        order.refresh_from_db()
        self.assertEqual(order.status, "RECEIVED")

        # 7. Dashboard and reports use the real figures
        board = c.get(reverse("dashboard"), {"range": "7"})
        profit = board.context["profit"]
        self.assertEqual((profit["net_sales"], profit["cogs"], profit["gross_profit"]),
                         (Decimal("3500.00"), Decimal("2800.00"), Decimal("700.00")))
        self.assertEqual(profit["stock_bought"], Decimal("8920.00"))  # 50 x 80 + 60 x 82
        for kind in ("valuation", "movement", "suppliers"):
            url = reverse("report", args=[kind])
            self.assertEqual(c.get(url).status_code, 200)
            self.assertEqual(c.get(url, {"export": "csv"}).status_code, 200)
            self.assertTrue(c.get(url, {"export": "pdf"}).content.startswith(b"%PDF"))
        month = today.strftime("%Y-%m")
        c.post(reverse("monthly_report"), {"month": month, "language": "ne"})
        self.assertContains(c.get(reverse("monthly_report"), {"month": month, "language": "ne"}), "कुल बिक्री")

        # 8. Cancelling a sale returns the stock and lowers profit
        c.post(reverse("sale_cancel", args=[sale.pk]))
        self.assertEqual(stock_of(rice), 85)
        profit = c.get(reverse("dashboard"), {"range": "7"}).context["profit"]
        self.assertEqual(profit["gross_profit"], Decimal("500.00"))

        # 9. Another shop sees none of it
        other = User.objects.create_user("other")
        Business.objects.create(owner=other, name="Other")
        c.force_login(other)
        for name, pk in [("order_detail", order.pk), ("sale_receipt", sale.pk),
                         ("supplier_detail", supplier.pk), ("product_edit", rice.pk)]:
            self.assertEqual(c.get(reverse(name, args=[pk])).status_code, 404, name)


@override_settings(GEMINI_API_KEY="")
class DashboardAndSmokeTests(TestCase):
    def setUp(self):
        call_command("seed_demo", stdout=StringIO())
        self.user = User.objects.get(username="demo")
        self.shop = self.user.business
        self.client.force_login(self.user)

    def test_range_filter_and_fallback(self):
        for value, expected in [("7", 7), ("30", 30), ("90", 90), ("5", 30), ("abc", 30), (None, 30)]:
            params = {} if value is None else {"range": value}
            self.assertEqual(self.client.get(reverse("dashboard"), params).context["span"], expected)

    def test_cards_link_to_real_pages_and_charts_use_categories(self):
        rice = Product.objects.get(business=self.shop, name="Rice")
        rice.category = "Grains"
        rice.save()
        page = self.client.get(reverse("dashboard"))
        for name in ("sales_list", "product_list", "alerts", "supplier_list", "expiry_list"):
            self.assertContains(page, f'href="{reverse(name)}"')
        data = json.loads(page.content.decode().split('id="chart-data" type="application/json">')[1].split("</script>")[0])
        self.assertIn("Grains", data["category"]["labels"])

    def test_dashboard_and_report_profit_agree(self):
        create_sale(self.shop, self.user, [(Product.objects.get(business=self.shop, name="Rice"),
                                            Decimal("3"), Decimal("120"))])
        today = timezone.localdate()
        month = today.strftime("%Y-%m")
        start, end = today.replace(day=1), (today.replace(day=28) + timedelta(days=4)).replace(day=1)
        figures, facts = sales_profit(self.shop, start, end), month_facts(self.shop, month)
        self.assertEqual(float(figures["gross_profit"]), facts["gross_profit"])
        self.assertEqual(float(figures["net_sales"]), facts["net_sales"])
        self.assertEqual(float(figures["cogs"]), facts["cost_of_goods_sold"])

    def test_every_page_opens_and_every_route_is_covered(self):
        rice = Product.objects.get(business=self.shop, name="Rice")
        sale = create_sale(self.shop, self.user, [(rice, Decimal("1"), Decimal("100"))])
        order = PurchaseOrder.objects.filter(business=self.shop).first()
        plain = ["about", "alerts", "assistant", "audit_log", "business_settings", "dashboard",
                 "expiry_list", "food_management", "forecast", "import_products", "monthly_report", "notifications",
                 "order_create", "order_list", "product_add", "product_list", "receive_stock",
                 "record_sale", "reports", "sale_new", "sales_list", "suggestion_history",
                 "suggestions", "supplier_add", "supplier_list", "team", "whatif", "write_off"]
        with_id = {"order_detail": order.pk, "order_pdf": order.pk, "product_edit": rice.pk,
                   "sale_receipt": sale.pk, "sale_receipt_pdf": sale.pk,
                   "supplier_detail": order.supplier_id}
        post_only = {"order_cancel", "order_close", "sale_cancel"}
        for name in plain:
            response = self.client.get(reverse(name), follow=True)  # record_sale may redirect
            self.assertEqual(response.status_code, 200, name)
        for name, pk in with_id.items():
            self.assertEqual(self.client.get(reverse(name, args=[pk])).status_code, 200, name)
        for kind in ("valuation", "movement", "suppliers"):
            self.assertEqual(self.client.get(reverse("report", args=[kind])).status_code, 200, kind)
        routed = {p.name for p in app_urls.urlpatterns if getattr(p, "name", None)}
        covered = set(plain) | set(with_id) | post_only | {"report"}
        self.assertEqual(routed - covered, set(), "a route has no smoke test")