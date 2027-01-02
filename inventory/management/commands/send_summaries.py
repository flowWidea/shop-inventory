"""Send the daily stock summary, or the weekly valuation report with --weekly, right now."""
from django.core.management.base import BaseCommand

from inventory.email_reports import send_daily_summary, send_weekly_valuation
from inventory.models import Business


class Command(BaseCommand):
    help = ("Email the daily stock summary to every shop that turned it on. "
            "Use --weekly for the inventory valuation report. Safe to run more than once.")

    def add_arguments(self, parser):
        parser.add_argument("--weekly", action="store_true",
                            help="send the weekly inventory valuation report instead")

    def handle(self, *args, **options):
        sender = send_weekly_valuation if options["weekly"] else send_daily_summary
        for business in Business.objects.all():
            try:
                sent = sender(business)
            except Exception as problem:  # one shop must not stop the others
                self.stderr.write(f"{business.name}: failed ({problem})")
            else:
                self.stdout.write(f"{business.name}: {'sent' if sent else 'nothing sent'}")