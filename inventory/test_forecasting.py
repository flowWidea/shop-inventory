from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from .forecasting import backtest, forecast, reorder_plan
from .models import Business


class MathTests(SimpleTestCase):
    def test_steady_demand_needs_no_safety_stock(self):
        plan = reorder_plan([10] * 28, lead_days=3, stock=20)
        self.assertEqual((plan["safety"], plan["point"], plan["order"]), (0, 30, 150))

    def test_rising_sales_give_a_rising_forecast(self):
        self.assertEqual([f[0] for f in forecast([10, 20, 30, 40])], [50, 60, 70, 80])
        self.assertEqual(backtest([10, 20, 30, 40, 50, 60, 70, 80]), 0)

    def test_short_or_empty_history_gives_no_plan(self):
        self.assertIsNone(reorder_plan([5] * 13, 3, 10))
        self.assertIsNone(reorder_plan([0] * 30, 3, 10))


class PageTests(TestCase):
    def test_seeded_demo_shows_forecast_and_risk(self):
        call_command("seed_demo", stdout=StringIO())
        self.client.force_login(User.objects.get(username="demo"))
        response = self.client.get(reverse("forecast"), {"service": "bad", "product": "x"})
        self.assertContains(response, "At risk")
        self.assertContains(response, "Back-test")

    def test_new_shop_and_other_shops_data(self):
        call_command("seed_demo", stdout=StringIO())
        user = User.objects.create_user("new")
        Business.objects.create(owner=user, name="New")
        self.client.force_login(user)
        self.assertNotContains(self.client.get(reverse("forecast")), "Rice")