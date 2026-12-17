from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from .insights import build_report, demand_anomalies
from .models import Business


class AnomalyRuleTests(SimpleTestCase):
    def test_steady_sales_raise_nothing(self):
        self.assertEqual(demand_anomalies([5] * 42), [])

    def test_spike_and_drop_are_found(self):
        self.assertIn("spiked to 30", demand_anomalies([5] * 41 + [30])[0])
        self.assertIn("fell to 0", demand_anomalies([5] * 35 + [0] * 7)[0])

    def test_short_history_is_ignored(self):
        self.assertEqual(demand_anomalies([5] * 41), [])


class ReportTests(TestCase):
    def setUp(self):
        call_command("seed_demo", stdout=StringIO())
        self.user = User.objects.get(username="demo")

    def test_demo_data_shows_each_kind(self):
        alerts, insights = build_report(self.user.business)
        kinds = {a["kind"] for a in alerts}
        for kind in ["Stockout risk", "Unusual demand", "Overdue order", "Supplier delivery"]:
            self.assertIn(kind, kinds)
        self.assertTrue(any("Rice is projected to rise" in text for text in insights))

    def test_page_shows_only_own_shop(self):
        user = User.objects.create_user("new")
        Business.objects.create(owner=user, name="New")
        self.client.force_login(user)
        response = self.client.get(reverse("alerts"))
        self.assertContains(response, "Nothing needs attention")
        self.assertNotContains(response, "Rice")