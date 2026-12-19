"""Stored in-app notices. Running generate() twice never creates the same notice twice."""
from datetime import timedelta

from django.utils import timezone

from .business_settings import get_settings
from .models import Notification, PurchaseOrder, StockBatch
from .recommend import plan_for, stocked_products
from .sms import SmsError, configured, send_sms, valid_mobile

MAX_SMS_ATTEMPTS = 3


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





def send_pending_sms(business):
    """Text the shop's phone about recent unsent notices. Returns the number sent.

    Failed notices are tried again on the next run (up to 3 times). A notice that was
    sent is never sent again, so retrying cannot create duplicate messages."""
    config = get_settings(business)
    if not (config.sms_alerts and configured() and valid_mobile(business.phone)):
        return 0
    pending = list(Notification.objects.filter(
        business=business, read_at=None, sms_status__in=["", "failed"],
        sms_attempts__lt=MAX_SMS_ATTEMPTS,
        created_at__gte=timezone.now() - timedelta(days=2),
    )[:5])
    if not pending:
        return 0
    text = ("SmartStock: " + " | ".join(n.message for n in pending))[:300]
    try:
        send_sms(business.phone, text)
    except SmsError:
        for note in pending:
            note.sms_attempts += 1
            note.sms_status = "failed"
            note.save(update_fields=["sms_attempts", "sms_status"])
        return 0
    for note in pending:
        note.sms_status = "sent"
        note.save(update_fields=["sms_status"])
    return len(pending)