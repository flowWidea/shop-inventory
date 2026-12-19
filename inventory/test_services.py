import io
import json
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .assistant import answer, provider
from .business_settings import get_settings
from .models import Business, Notification, Product
from .notifications import generate, send_pending_sms
from .report_ai import generate_report
from .services import receive_stock
from .sms import SmsError, send_sms, valid_mobile

SMS = dict(SPARROW_TOKEN="secret-token", SPARROW_FROM="Demo")


def reply(payload):
    return io.BytesIO(json.dumps(payload).encode())


class GeminiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("owner")
        self.shop = Business.objects.create(owner=self.user, name="Shop")

    @override_settings(
        AI_PROVIDER="gemini",
        GEMINI_API_KEY="test-key",
        GEMINI_MODEL="gemini-test-model",
    )
    def test_provider_choice(self):
        self.assertEqual(
            provider(),
            ("Gemini", "gemini-test-model"),
        )

    @override_settings(
        AI_PROVIDER="gemini",
        GEMINI_API_KEY="",
    )
    def test_falls_back_without_key(self):
        text, source = answer(self.shop, "How much stock?")
        self.assertIn("Built-in answer", source)


@override_settings(**SMS)
class SmsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("owner")
        self.shop = Business.objects.create(owner=self.user, name="Shop", phone="9812345678")
        rice = Product.objects.create(business=self.shop, name="Rice", reorder_level=20)
        receive_stock(rice, Decimal("5"), Decimal("1"))
        config = get_settings(self.shop)
        config.sms_alerts = True
        config.save()
        generate(self.shop)

    def test_number_check_and_request(self):
        self.assertTrue(valid_mobile("9812345678"))
        self.assertFalse(valid_mobile("0612345678") or valid_mobile("981234"))
        with patch("inventory.sms.request.urlopen", return_value=reply({"response_code": 200})) as call:
            send_sms("9812345678", "Hello")
        sent = call.call_args[0][0]
        self.assertIn(b"to=9812345678", sent.data)
        self.assertIn(b"from=Demo", sent.data)

    def test_sent_once_and_never_duplicated(self):
        with patch("inventory.sms.request.urlopen", return_value=reply({"response_code": 200})) as call:
            first = send_pending_sms(self.shop)
            second = send_pending_sms(self.shop)
        self.assertGreaterEqual(first, 1)
        self.assertEqual((second, call.call_count), (0, 1))
        self.assertEqual(Notification.objects.exclude(sms_status="sent").count(), 0)

    def test_failures_retry_then_stop(self):
        bad = HTTPError("u", 403, "x", {}, io.BytesIO(b'{"response_code":1002,"response":"Invalid Token"}'))
        with patch("inventory.sms.request.urlopen", side_effect=bad):
            self.assertEqual(send_pending_sms(self.shop), 0)
        self.assertEqual(Notification.objects.filter(sms_status="failed", sms_attempts=1).count(),
                         Notification.objects.count())
        with patch("inventory.sms.request.urlopen", return_value=reply({"response_code": 200})):
            self.assertGreaterEqual(send_pending_sms(self.shop), 1)  # retry works
        Notification.objects.update(sms_status="failed", sms_attempts=3)
        with patch("inventory.sms.request.urlopen") as call:
            self.assertEqual(send_pending_sms(self.shop), 0)
        call.assert_not_called()

    def test_error_text_never_contains_the_token(self):
        bad = HTTPError("u", 403, "x", {}, io.BytesIO(b'{"response_code":1002,"response":"Invalid Token"}'))
        with patch("inventory.sms.request.urlopen", side_effect=bad):
            with self.assertRaises(SmsError) as caught:
                send_sms("9812345678", "x")
        self.assertNotIn("secret-token", str(caught.exception))
        self.assertIn("Invalid Token", str(caught.exception))

    def test_nothing_is_sent_when_off_or_unconfigured(self):
        config = get_settings(self.shop)
        config.sms_alerts = False
        config.save()
        with patch("inventory.sms.request.urlopen") as call:
            self.assertEqual(send_pending_sms(self.shop), 0)
            with override_settings(SPARROW_TOKEN=""):
                config.sms_alerts = True
                config.save()
                self.assertEqual(send_pending_sms(self.shop), 0)
            self.shop.phone = "01234567"
            self.assertEqual(send_pending_sms(self.shop), 0)
        call.assert_not_called()

    def test_command_and_settings_page(self):
        with patch("inventory.sms.request.urlopen", return_value=reply({"response_code": 200})):
            out = StringIO()
            call_command("check_alerts", stdout=out)
        self.assertIn("sent by SMS", out.getvalue())
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("business_settings")), "Also send new notices by SMS")