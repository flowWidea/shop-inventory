"""Emails that are not alerts: purchase orders to suppliers, the daily stock summary
and the weekly inventory valuation report."""
import csv
import io
import logging
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone
from django.utils.html import escape

from .alert_email import EmailError, configured, deliver, make_message, recipient, valid_email
from .business_settings import get_settings
from .models import EmailLog, PurchaseOrder, StockBatch
from .recommend import stocked_products
from .reports import valuation

log = logging.getLogger(__name__)


def _send_once(business, key, message):
    """Send a message at most once for this key. The key is saved before sending so two
    runs at the same moment cannot both send; it is removed again if sending fails, so
    the next run tries again. Returns True if the email was sent."""
    entry, is_new = EmailLog.objects.get_or_create(business=business, key=key)
    if not is_new:
        return False
    try:
        deliver(message)
    except Exception as problem:
        entry.delete()
        if isinstance(problem, EmailError):
            return False
        raise
    return True


def _html(title, lines):
    items = "".join(f"<li style='margin:0 0 6px'>{escape(line)}</li>" for line in lines)
    return (f"<div style='font-family:Segoe UI,Arial,sans-serif;color:#0d1b4d;max-width:560px'>"
            f"<h2 style='margin:0 0 10px;color:#2742d8'>{escape(title)}</h2>"
            f"<ul style='padding-left:18px;margin:0'>{items}</ul></div>")


def _ready(business, flag):
    """(settings, address) when this email is switched on and can be sent, else None."""
    config = get_settings(business)
    to = recipient(business, config)
    if getattr(config, flag) and configured() and valid_email(to):
        return config, to
    return None


def send_order_to_supplier(order):
    """Email a new purchase order to its supplier. Returns True if it was sent.
    Only when the shop switched this on and the supplier has an email address."""
    business, supplier = order.business, order.supplier
    config = get_settings(business)
    if not (config.email_orders_to_suppliers and configured() and valid_email(supplier.email)):
        return False
    owner_email = recipient(business, config)
    lines = []
    for item in order.items.select_related("product"):
        name = f"{item.product.name} ({item.product.sku})" if item.product.sku else item.product.name
        lines.append(f"{name}: {float(item.quantity_ordered):g} {item.product.unit} at "
                     f"{config.currency_symbol} {item.unit_cost:.2f} each")
    contact = " | ".join(part for part in (
        business.phone, config.address,
        f"PAN/VAT {config.pan_vat_number}" if config.pan_vat_number else "") if part)
    head = [f"Hello {supplier.name},",
            f"{business.name} would like to order the following (purchase order #{order.pk}):"]
    tail = [f"Total: {config.currency_symbol} {order.total:.2f}",
            f"Please deliver by {order.expected_date:%Y-%m-%d}."]
    if contact:
        tail.append(f"Contact: {contact}")
    text = "\n".join(head) + "\n\n" + "\n".join(f"- {line}" for line in lines) + "\n\n" + "\n".join(tail) + "\n"
    html = _html(f"Purchase Order #{order.pk} from {business.name}", head + lines + tail)
    message = make_message(supplier.email, f"Purchase Order #{order.pk} from {business.name}",
                           text, html, reply_to=owner_email if valid_email(owner_email) else None)
    deliver(message)
    return True


def notify_supplier(order_pk):
    """Called after an order is saved. An email problem must never break ordering."""
    try:
        order = PurchaseOrder.objects.select_related("business__owner", "supplier").get(pk=order_pk)
        send_order_to_supplier(order)
    except Exception as problem:
        log.warning("Purchase order %s was not emailed to the supplier: %s", order_pk, problem)


def send_daily_summary(business, today=None):
    """Email the daily stock summary. Returns True if it was sent; at most once a day."""
    ready = _ready(business, "email_daily_summary")
    if not ready:
        return False
    config, to = ready
    today = today or timezone.localdate()
    low = [p for p in stocked_products(business) if float(p.stock or 0) <= float(p.reorder_level)]
    out = [p for p in low if float(p.stock or 0) <= 0]
    expiring = list(StockBatch.objects.filter(
        product__business=business, quantity__gt=0,
        expiry_date__lte=today + timedelta(days=config.expiry_near_days),
    ).select_related("product").order_by("expiry_date")[:10])
    late = list(PurchaseOrder.objects.filter(
        business=business, status=PurchaseOrder.Status.ORDERED, expected_date__lt=today
    ).select_related("supplier"))
    count = len(low)
    subject = (f"Daily stock summary — {today:%Y-%m-%d} "
               f"({count} low-stock item{'s' if count != 1 else ''})")
    lines = [f"{count} low-stock item{'s' if count != 1 else ''}, {len(out)} of them out of stock."]
    lines += [f"Low: {p.name}{f' ({p.sku})' if p.sku else ''} has {float(p.stock or 0):g} {p.unit} "
              f"(reorder level {float(p.reorder_level):g})" for p in low[:15]]
    if count > 15:
        lines.append(f"...and {count - 15} more low-stock items. Open SmartStock to see them all.")
    lines += [f"Expiry: {b.product.name} has {float(b.quantity):g} "
              f"{'expired on' if b.expiry_date < today else 'expiring on'} {b.expiry_date:%Y-%m-%d}"
              for b in expiring]
    lines += [f"Overdue: order #{o.pk} from {o.supplier.name} is {(today - o.expected_date).days} days late"
              for o in late[:10]]
    text = f"{business.name}\n\n" + "\n".join(f"- {line}" for line in lines) + "\n"
    message = make_message(to, subject, text, _html(f"Daily stock summary for {business.name}", lines))
    return _send_once(business, f"daily:{today.isoformat()}", message)


def send_weekly_valuation(business, today=None):
    """Email the weekly inventory valuation report with a CSV copy. At most once a week."""
    ready = _ready(business, "email_weekly_valuation")
    if not ready:
        return False
    config, to = ready
    today = today or timezone.localdate()
    iso = today.isocalendar()
    _, headers, rows = valuation(business)
    products, total = rows[:-1], rows[-1][4]
    top = sorted(products, key=lambda row: Decimal(row[4]), reverse=True)[:10]
    lines = [f"Total stock value at cost: {config.currency_symbol} {total} across {len(products)} products."]
    lines += [f"{row[1]}{f' ({row[0]})' if row[0] else ''}: {config.currency_symbol} {row[4]} "
              f"({row[3]} in stock)" for row in top]
    text = f"{business.name}\n\n" + "\n".join(f"- {line}" for line in lines) + "\n\nThe full list is attached as a CSV file.\n"
    message = make_message(to, f"Weekly inventory valuation report — {business.name}", text,
                           _html(f"Weekly inventory valuation for {business.name}", lines))
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(headers)
    writer.writerows(rows)
    message.attach("stock-valuation.csv", buffer.getvalue(), "text/csv")
    return _send_once(business, f"valuation:{iso[0]}-W{iso[1]}", message)