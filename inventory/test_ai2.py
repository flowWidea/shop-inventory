import io
import json
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .forecasting import accuracy, backtest_rows, demand_ahead
from .insights import build_report
from .models import (AiCall, Business, MonthlyReport, Membership, Product,
                     PurchaseOrder, RecommendationLog, StockMovement, Supplier)
from .report_ai import generate_report, month_facts
from .sales_service import create_sale
from .services import receive_stock


class MathTests(SimpleTestCase):
    def test_steady_demand_projects_flat(self):
        self.assertEqual((demand_ahead([10] * 28, 7), demand_ahead([10] * 28, 30)), (70, 300))
        self.assertIsNone(demand_ahead([10] * 5, 7))

    def test_accuracy_of_a_straight_trend(self):
        rows = backtest_rows([10, 20, 30, 40, 50, 60, 70, 80])
        self.assertEqual(accuracy(rows), 100)
        self.assertEqual(accuracy([(10, 20)]), 50)
        self.assertIsNone(accuracy([(5, 0)]))


class DemoTests(TestCase):
    def setUp(self):
        call_command("seed_demo", stdout=StringIO())
        self.user = User.objects.get(username="demo")
        self.shop = self.user.business
        self.client.force_login(self.user)

    def test_forecast_page_shows_7_and_30_day_figures_and_accuracy(self):
        response = self.client.get(reverse("forecast"))
        self.assertContains(response, "Next 30 days")
        self.assertContains(response, "forecast accuracy")

    def test_overstock_alert(self):
        soap = Product.objects.get(business=self.shop, name="Soap")
        receive_stock(soap, Decimal("5000"), Decimal("10"))
        kinds = {a["kind"] for a in build_report(self.shop)[0]}
        self.assertIn("Overstock", kinds)

    def test_whatif_changes_the_plan_and_changes_nothing_else(self):
        rice = Product.objects.get(business=self.shop, name="Rice")
        before = StockMovement.objects.count()
        base = {"product": rice.pk, "demand_change": "0", "extra_stock": "0", "service": "95"}
        same = self.client.get(reverse("whatif"), base)
        double = self.client.get(reverse("whatif"), dict(base, demand_change="100", lead_days="10"))
        self.assertEqual(same.context["result"]["base"], same.context["result"]["scenario"])
        scenario = double.context["result"]["scenario"]
        self.assertLess(scenario["days_left"], double.context["result"]["base"]["days_left"])
        self.assertGreater(scenario["point"], double.context["result"]["base"]["point"])
        self.assertEqual(StockMovement.objects.count(), before)

    def test_whatif_rejects_bad_input_and_other_shops(self):
        rice = Product.objects.get(business=self.shop, name="Rice")
        self.assertContains(self.client.get(reverse("whatif"), {"product": rice.pk, "demand_change": "900",
                            "extra_stock": "0", "service": "95"}), "less than or equal to 500")
        other = User.objects.create_user("other")
        Business.objects.create(owner=other, name="Other")
        self.client.force_login(other)
        response = self.client.get(reverse("whatif"), {"product": rice.pk, "demand_change": "0",
                                                       "extra_stock": "0", "service": "95"})
        self.assertIsNone(response.context["result"])

    def test_approved_suggestion_is_logged_with_reasons(self):
        from .recommend import suggestions
        supplier = next(iter(suggestions(self.shop)[0]))
        self.client.post(reverse("suggestions"), {"supplier": supplier})
        entry = RecommendationLog.objects.get()
        self.assertIn("supplier score", entry.explanation)
        self.assertEqual(entry.order.status, PurchaseOrder.Status.ORDERED)
        self.assertContains(self.client.get(reverse("suggestion_history")), "Reliable Suppliers")


class ReportTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("owner")
        self.shop = Business.objects.create(owner=self.user, name="Shop")
        self.rice = Product.objects.create(business=self.shop, name="Rice")
        receive_stock(self.rice, Decimal("50"), Decimal("80"))
        create_sale(self.shop, self.user, [(self.rice, Decimal("10"), Decimal("100"))])
        self.month = timezone.localdate().strftime("%Y-%m")
        self.client.force_login(self.user)

    @override_settings(GEMINI_API_KEY="")
    def test_figures_and_fallback_in_both_languages(self):
        facts = month_facts(self.shop, self.month)
        self.assertEqual((facts["net_sales"], facts["cost_of_goods_sold"], facts["gross_profit"]), (1000.0, 800.0, 200.0))
        self.assertIn("not net profit", generate_report(self.shop, self.month, "en").text)
        nepali = generate_report(self.shop, self.month, "ne")
        self.assertIn("कुल बिक्री", nepali.text)
        self.assertIn("खुद मुनाफा होइन", nepali.text)
        generate_report(self.shop, self.month, "en")
        self.assertEqual(MonthlyReport.objects.count(), 2)

    @override_settings(GEMINI_API_KEY="test")
    def test_ai_text_is_used_and_limits_apply(self):
        body = json.dumps({"candidates": [{"content": {"parts": [{"text": "AI wrote this"}]}}]})
        with patch("inventory.assistant.request.urlopen", return_value=io.BytesIO(body.encode())) as call:
            report = generate_report(self.shop, self.month, "en")
        self.assertEqual(report.text, "AI wrote this")
        self.assertIn("gross_profit", call.call_args[0][0].data.decode())
        with override_settings(AI_DAILY_LIMIT=1):
            report = generate_report(self.shop, self.month, "en")
        self.assertIn("daily AI limit", report.source)
        self.assertEqual(AiCall.objects.count(), 1)

    @override_settings(GEMINI_API_KEY="test")
    def test_failure_falls_back(self):
        from urllib.error import URLError
        with patch("inventory.assistant.request.urlopen", side_effect=URLError("down")):
            report = generate_report(self.shop, self.month, "en")
        self.assertIn("Built-in summary", report.source)

    @override_settings(GEMINI_API_KEY="")
    def test_page_input_and_permissions(self):
        response = self.client.post(reverse("monthly_report"), {"month": "bad", "language": "xx"}, follow=True)
        self.assertContains(response, "Monthly report for")
        sam = User.objects.create_user("sam")
        Membership.objects.create(user=sam, business=self.shop)
        self.client.force_login(sam)
        self.assertEqual(self.client.get(reverse("monthly_report")).status_code, 403)
        self.assertEqual(self.client.get(reverse("whatif")).status_code, 403)