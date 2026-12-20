"""Check the mail login in .env: python manage.py send_test_email you@example.com"""
from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand, CommandError

from inventory.alert_email import configured, valid_email


class Command(BaseCommand):
    help = "Send one test email to confirm that email alerts will reach a real inbox."

    def add_arguments(self, parser):
        parser.add_argument("to", help="Address to send the test to")

    def handle(self, *args, **options):
        to = options["to"]
        if not valid_email(to):
            raise CommandError(f"{to} is not a valid email address.")
        if not configured():
            raise CommandError("Set EMAIL_HOST_USER and EMAIL_HOST_PASSWORD in .env first (see the README).")
        try:
            send_mail("SmartStock test email",
                      "If you can read this, SmartStock can send email alerts.",
                      settings.DEFAULT_FROM_EMAIL, [to])
        except Exception as problem:  # show the reason: wrong password, blocked port...
            raise CommandError(f"Could not send: {type(problem).__name__}: {problem}")
        self.stdout.write(self.style.SUCCESS(f"Test email sent to {to} from {settings.DEFAULT_FROM_EMAIL}."))