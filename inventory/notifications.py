"""Stored in-app notices. Running generate() twice never creates the same notice twice."""
from datetime import timedelta

from django.db.models import F
from django.utils import timezone

from .business_settings import get_settings
from .models import Notification, PurchaseOrder, StockBatch
from .recommend import plan_for, stocked_products
from .alert_email import EmailError, configured, recipient, send_alert_email, valid_email

MAX_EMAIL_ATTEMPTS = 3
MAX_PER_EMAIL = 20  # more waiting notices go out in the next email, none are dropped


def generate(business):
    """Create any new notices for one shop. Returns how many were created."""
    config = get_settings(business)
    today = timezone.localdate()
    iso = today.isocalendar()
    week = f"{iso[0]}-W{iso[1]}"
    created = 0

    def add(kind, key, message):
        nonlocal created
        _, new = Notification.objects.get_or_create(
            business=business, key=key[:80],
            defaults={"kind": kind, "message": message[:200]},
        )
        created += new

    if config.notify_low_stock or config.notify_risk:
        for product in stocked_products(business):
            stock = float(product.stock or 0)
            if config.notify_low_stock and stock <= product.reorder_level:
                level = "Out of stock" if stock <= 0 else "Low stock"
                add("low_stock", f"low:{product.pk}:{week}",
                    f"{level}: {product.name} has {stock:g} {product.unit} "
                    f"(reorder level {product.reorder_level:g}).")
            if config.notify_risk:
                plan, _, lead = plan_for(product)
                if plan and plan["at_risk"] and plan["days_left"] < lead:
                    add("risk", f"risk:{product.pk}:{week}",
                        f"Stockout risk: {product.name} may run out in about "
                        f"{plan['days_left']} days, before a delivery ({lead} days).")

    if config.notify_expiry:
        batches = StockBatch.objects.filter(
            product__business=business, quantity__gt=0,
            expiry_date__lte=today + timedelta(days=config.expiry_far_days),
        ).select_related("product")
        for batch in batches:
            days = (batch.expiry_date - today).days
            tier = ("expired" if days < 0 else "near" if days <= config.expiry_near_days
                    else "mid" if days <= config.expiry_mid_days else "far")
            what = "expired on" if days < 0 else "expires on"
            add("expiry", f"expiry:{batch.pk}:{tier}",
                f"{batch.product.name}: {batch.quantity:g} {what} {batch.expiry_date:%Y-%m-%d}.")

    if config.notify_overdue:
        late = PurchaseOrder.objects.filter(
            business=business, status=PurchaseOrder.Status.ORDERED, expected_date__lt=today
        ).select_related("supplier")
        for order in late:
            add("overdue", f"overdue:{order.pk}:{week}",
                f"Order #{order.pk} from {order.supplier.name} is "
                f"{(today - order.expected_date).days} days overdue.")
    return created





def send_pending_emails(business):
    """Email the shop about recent unsent notices. Returns the number of notices emailed.

    Failed notices are tried again on the next run (up to 3 times). A notice that was
    sent is never sent again, so retrying cannot create duplicate emails."""
    config = get_settings(business)
    to = recipient(business, config)
    if not (config.email_alerts and configured() and valid_email(to)):
        return 0
    pending = list(Notification.objects.filter(
        business=business, read_at=None, email_status__in=["", "failed"],
        email_attempts__lt=MAX_EMAIL_ATTEMPTS,
        created_at__gte=timezone.now() - timedelta(days=2),
    ).order_by("created_at", "pk")[:MAX_PER_EMAIL])
    if not pending:
        return 0
    ids = [n.pk for n in pending]
    try:
        send_alert_email(to, business.name, [n.message for n in pending])
    except EmailError:
        Notification.objects.filter(pk__in=ids).update(
            email_attempts=F("email_attempts") + 1, email_status="failed")
        return 0
    Notification.objects.filter(pk__in=ids).update(email_status="sent")
    return len(ids)