from django.db.models import Q, Sum
from django.utils import timezone

from .models import GoodsReceiptItem, PurchaseOrder


def supplier_score(supplier):
    """Timing and quantity, plus quality once damaged goods have been recorded.
    Overdue and supplier-cancelled orders score zero."""
    status = PurchaseOrder.Status
    orders = supplier.orders.filter(
        Q(status=status.RECEIVED)
        | Q(status=status.ORDERED, expected_date__lt=timezone.localdate())
        | Q(status=status.CANCELLED, cancelled_by_supplier=True)
    ).prefetch_related("items")

    total = on_time = 0
    fills = []
    for order in orders:
        received = order.status == status.RECEIVED
        total += 1
        on_time += received and order.received_date <= order.expected_date
        fills += [
            min(item.quantity_received / item.quantity_ordered, 1) if received else 0
            for item in order.items.all()
        ]

    if not total or not fills:
        return None
    on_time_rate = on_time / total * 100
    fill_rate = float(sum(fills) / len(fills)) * 100
    totals = GoodsReceiptItem.objects.filter(receipt__order__supplier=supplier).aggregate(
        good=Sum("quantity_good"), bad=Sum("quantity_damaged"))
    good, bad = totals["good"] or 0, totals["bad"] or 0
    quality = float(good / (good + bad)) * 100 if good + bad else 100.0
    parts = [on_time_rate, fill_rate] + ([quality] if good + bad else [])
    return {
        "quality": round(quality),
        "orders": total,
        "on_time": round(on_time_rate),
        "fill": round(fill_rate),
        "score": round(sum(parts) / len(parts)),
    }