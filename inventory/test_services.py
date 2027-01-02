import io
import json
import smtplib
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core import mail
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .assistant import answer, provider
from .business_settings import get_settings
from .models import Business, Notification, Product
from .alert_email import EmailError, build_message, configured, send_alert_email
from .notifications import generate, send_pending_emails
from .report_ai import generate_report
from .services import receive_stock
from .tasks import check_shop_alerts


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


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="smartstock@example.com",
)
class EmailTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("owner", email="owner@example.com")
        self.shop = Business.objects.create(
            owner=self.user, name="Shop", phone="9812345678"
        )
        rice = Product.objects.create(
            business=self.shop, name="Rice", reorder_level=20
        )
        receive_stock(rice, Decimal("5"), Decimal("1"))

        self.config = get_settings(self.shop)
        self.config.email_alerts = True
        self.config.alert_email = "shop@example.com"
        self.config.save()

        generate(self.shop)
        mail.outbox.clear()

    def test_email_content(self):
        self.assertGreaterEqual(send_pending_emails(self.shop), 1)
        (message,) = mail.outbox

        self.assertEqual(message.to, ["shop@example.com"])
        self.assertEqual(message.subject, "Low stock alert: Rice — 5 remaining")
        self.assertIn("Shop", message.body)
        self.assertIn("Rice", message.body)

        html, kind = message.alternatives[0]
        self.assertEqual(kind, "text/html")
        self.assertIn("Rice", html)

    def test_html_part_escapes_shop_name(self):
        message = build_message(
            "a@example.com",
            "<b>Shop</b>\nX",
            ["<script>alert(1)</script>"],
        )
        html = message.alternatives[0][0]

        self.assertNotIn("<script>", html)
        self.assertNotIn("\n", message.subject)

    def test_sent_once_and_never_duplicated(self):
        first = send_pending_emails(self.shop)
        second = send_pending_emails(self.shop)

        self.assertGreaterEqual(first, 1)
        self.assertEqual((second, len(mail.outbox)), (0, 1))
        self.assertEqual(
            Notification.objects.exclude(email_status="sent").count(), 0
        )

    def test_failures_retry_then_stop(self):
        with patch(
            "inventory.alert_email.EmailMultiAlternatives.send",
            side_effect=smtplib.SMTPException("down"),
        ):
            self.assertEqual(send_pending_emails(self.shop), 0)

        self.assertEqual(
            Notification.objects.filter(
                email_status="failed", email_attempts=1
            ).count(),
            Notification.objects.count(),
        )

        self.assertGreaterEqual(send_pending_emails(self.shop), 1)

        Notification.objects.update(email_status="failed", email_attempts=3)
        mail.outbox.clear()

        self.assertEqual(send_pending_emails(self.shop), 0)
        self.assertEqual(mail.outbox, [])

    @override_settings(EMAIL_HOST_PASSWORD="secret-pass")
    def test_error_text_never_contains_the_password(self):
        bad = smtplib.SMTPAuthenticationError(
            535, b"Username and Password not accepted"
        )

        with patch(
            "inventory.alert_email.EmailMultiAlternatives.send",
            side_effect=bad,
        ):
            with self.assertRaises(EmailError) as caught:
                send_alert_email("a@example.com", "Shop", ["x"])

        self.assertNotIn("secret-pass", str(caught.exception))

    def test_nothing_is_sent_when_off_unconfigured_or_no_address(self):
        self.config.email_alerts = False
        self.config.save()

        self.assertEqual(send_pending_emails(self.shop), 0)

        self.config.email_alerts = True
        self.config.save()

        smtp = dict(
            EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
            EMAIL_HOST_USER="",
            EMAIL_HOST_PASSWORD="",
        )

        with override_settings(**smtp):
            self.assertFalse(configured())
            self.assertEqual(send_pending_emails(self.shop), 0)

        self.config.alert_email = ""
        self.config.save()

        self.user.email = ""
        self.user.save()

        self.assertEqual(send_pending_emails(self.shop), 0)
        self.assertEqual(mail.outbox, [])

    def test_falls_back_to_the_owner_account_email(self):
        self.config.alert_email = ""
        self.config.save()

        send_pending_emails(self.shop)

        self.assertEqual(mail.outbox[0].to, ["owner@example.com"])

    def test_more_than_one_batch_loses_nothing(self):
        for i in range(25):
            Notification.objects.create(
                business=self.shop,
                kind="low_stock",
                key=f"extra:{i}",
                message=f"Notice {i}",
            )

        total = Notification.objects.count()
        sent = (
            send_pending_emails(self.shop)
            + send_pending_emails(self.shop)
        )

        self.assertEqual(sent, total)
        self.assertEqual(len(mail.outbox), 2)

    def test_command_and_celery_task(self):
        out = StringIO()

        call_command("check_alerts", stdout=out)
        self.assertIn("emailed", out.getvalue())

        Notification.objects.update(email_status="", email_attempts=0)

        result = check_shop_alerts.apply(args=[self.shop.pk]).get()
        self.assertIn("emailed", result)
        self.assertGreaterEqual(len(mail.outbox), 2)

    def test_settings_page_and_validation(self):
        self.client.force_login(self.user)

        page = self.client.get(reverse("business_settings"))
        self.assertContains(page, "Also email new notices")
        self.assertContains(page, "Email address for alerts")
        self.assertNotContains(page, "SMS")

        data = {
            f: page.context["form"][f].value()
            for f in page.context["form"].fields
        }
        data = {
            k: v for k, v in data.items()
            if v is not None and v is not False
        }

        data.update(email_alerts="on", alert_email="")

        self.user.email = ""
        self.user.save()

        bad = self.client.post(reverse("business_settings"), data)
        self.assertContains(
            bad, "Enter an email address to receive alerts"
        )

        data["alert_email"] = "not-an-email"
        self.assertEqual(
            self.client.post(
                reverse("business_settings"), data
            ).status_code,
            200,
        )

        data["alert_email"] = "new@example.com"
        self.assertEqual(
            self.client.post(
                reverse("business_settings"), data
            ).status_code,
            302,
        )

        self.assertEqual(
            get_settings(self.shop).alert_email,
            "new@example.com",
        )

    def test_send_test_email_command(self):
        call_command(
            "send_test_email",
            "me@example.com",
            stdout=StringIO(),
        )

        self.assertEqual(mail.outbox[0].to, ["me@example.com"])

        with self.assertRaises(CommandError):
            call_command("send_test_email", "nope")