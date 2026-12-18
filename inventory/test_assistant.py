import io
import json
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch
from urllib.error import URLError

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import Business, Membership, Product, StockMovement
from .reports import make_pdf, movement
from .services import receive_stock, record_sale


class AssistantAndTurnoverTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("owner")
        self.shop = Business.objects.create(owner=self.user, name="Shop")
        self.rice = Product.objects.create(business=self.shop, name="Rice")
        batch = receive_stock(self.rice, Decimal("100"), Decimal("10"))
        StockMovement.objects.filter(batch=batch).update(
            created_at=timezone.now() - timedelta(days=60))
        record_sale(self.rice, Decimal("50"), Decimal("15"))
        self.client.force_login(self.user)

    def ask(self, question):
        return self.client.post(reverse("assistant"), {"question": question})

    def test_turnover_uses_cost_of_goods_and_average_inventory(self):
        row = movement(self.shop)[2][0]
        self.assertEqual(row[2:7], ["500.00", "750.00", "0.67", "8.11", "45"])

    def test_pdf_accepts_nepali_text(self):
        pdf = make_pdf("बिक्री", "पोखरा", ["सामान"], [["चामल"]])
        self.assertTrue(pdf.startswith(b"%PDF"))

    @override_settings(GEMINI_API_KEY="")
    def test_works_without_a_key(self):
        self.assertContains(self.ask("any overdue orders?"), "No purchase orders are overdue")
        self.assertContains(self.ask("what were my sales?"), "Rs 750.00")

    @override_settings(GEMINI_API_KEY="test")
    def test_shows_the_model_answer(self):
        body = json.dumps({"candidates": [{"content": {"parts": [{"text": "Fifty kg"}]}}]})
        with patch("inventory.assistant.request.urlopen",
                   return_value=io.BytesIO(body.encode())) as call:
            self.assertContains(self.ask("How much rice?"), "Fifty kg")
        self.assertIn("Rice", call.call_args[0][0].data.decode())

    @override_settings(GEMINI_API_KEY="test")
    def test_falls_back_when_the_service_fails(self):
        with patch("inventory.assistant.request.urlopen", side_effect=URLError("down")):
            self.assertContains(self.ask("sales?"), "Built-in answer")

    def test_staff_cannot_use_it(self):
        sam = User.objects.create_user("sam")
        Membership.objects.create(user=sam, business=self.shop)
        self.client.force_login(sam)
        self.assertEqual(self.ask("sales?").status_code, 403)