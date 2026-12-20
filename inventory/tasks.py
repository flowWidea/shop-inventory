"""Background jobs. Celery Beat starts check_all_alerts every morning (see CELERY_BEAT_SCHEDULE)."""

from celery import shared_task

from .models import Business
from .notifications import generate, send_pending_emails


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
