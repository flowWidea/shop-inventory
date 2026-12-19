"""Run daily (for example from Windows Task Scheduler) to create notifications."""
from django.core.management.base import BaseCommand, CommandError

from inventory.models import Business
from inventory.notifications import generate, send_pending_sms


class Command(BaseCommand):
    help = "Create in-app notifications for every shop. Safe to run more than once a day."

    def handle(self, *args, **options):
        failed = 0
        for business in Business.objects.all():
            try:
                count = generate(business)
                texts = send_pending_sms(business)
            except Exception as problem:  # one shop must not stop the others
                failed += 1
                self.stderr.write(f"{business.name}: failed ({problem})")
            else:
                self.stdout.write(f"{business.name}: {count} new notification(s), {texts} sent by SMS")
        if failed:
            raise CommandError(f"{failed} shop(s) failed. Run the command again to retry.")