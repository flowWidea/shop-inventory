"""Background jobs. Celery Beat starts check_all_alerts every morning (see CELERY_BEAT_SCHEDULE)."""
import logging

from celery import shared_task

from .email_reports import send_daily_summary, send_weekly_valuation
from .models import Business
from .notifications import generate, send_pending_emails

log = logging.getLogger(__name__)


@shared_task
def check_all_alerts():
    """Queue one job per shop, so one failing shop cannot stop the others."""
    ids = list(Business.objects.values_list("pk", flat=True))
    for pk in ids:
        check_shop_alerts.delay(pk)
    return len(ids)


@shared_task(autoretry_for=(Exception,), retry_backoff=60, retry_backoff_max=900, max_retries=3)
def check_shop_alerts(business_id):
    """Create new notices for one shop, then email any that are waiting.

    Safe to run twice: generate() never repeats a notice and send_pending_emails() never resends one.
    A failure is retried up to 3 times with a growing delay."""
    business = Business.objects.filter(pk=business_id).first()
    if business is None:
        return "shop no longer exists"
    created = generate(business)
    emailed = send_pending_emails(business)
    return f"{business.name}: {created} new notice(s), {emailed} emailed"


def _send_to_every_shop(sender):
    """Run one email sender for every shop; one failing shop must not stop the others."""
    sent = 0
    for business in Business.objects.all():
        try:
            sent += bool(sender(business))
        except Exception:
            log.exception("%s failed for shop %s", sender.__name__, business.pk)
    return sent


@shared_task
def send_daily_summaries():
    """Email the daily stock summary to every shop that turned it on. Safe to repeat."""
    return _send_to_every_shop(send_daily_summary)


@shared_task
def send_weekly_valuations():
    """Email the weekly valuation report to every shop that turned it on. Safe to repeat."""
    return _send_to_every_shop(send_weekly_valuation)