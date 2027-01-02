from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .models import (GoodsReceipt, GoodsReceiptItem, PurchaseOrder, PurchaseOrderItem,
                     SupplierProduct)
from .email_reports import notify_supplier
from .services import receive_stock

DEFAULT_LEAD_DAYS = 3


@transaction.atomic
def create_order(business, supplier, lines):
    """lines is a list of (product, quantity, unit_cost) tuples."""
    if not lines:
        raise ValueError("Add at least one product.")
    if supplier.business_id != business.pk:
        raise ValueError("Supplier belongs to another shop.")
    if any(product.business_id != business.pk for product, _, _ in lines):
        raise ValueError("Product belongs to another shop.")

    lead_times = SupplierProduct.objects.filter(
        supplier=supplier, product__in=[product for product, _, _ in lines]
    ).values_list("lead_time_days", flat=True)
    lead_days = max(lead_times, default=DEFAULT_LEAD_DAYS)

    order = PurchaseOrder.objects.create(
        business=business,
        supplier=supplier,
        expected_date=timezone.localdate() + timedelta(days=lead_days),
    )
    for product, quantity, unit_cost in lines:
        PurchaseOrderItem.objects.create(
            order=order,
            product=product,
            quantity_ordered=quantity,
            unit_cost=unit_cost,
        )
        # Email the supplier only after the order is safely saved.
    transaction.on_commit(lambda: notify_supplier(order.pk))
    return order


def lock_open_order(order):
    """Lock the order so it cannot be received or cancelled twice."""
    locked = PurchaseOrder.objects.select_for_update().get(pk=order.pk)
    if locked.status != PurchaseOrder.Status.ORDERED:
        raise ValueError("This order is already closed.")
    return locked


@transaction.atomic
def receive_order(order, received, user=None):
    """Record one delivery. received maps item id to
    (good_quantity, expiry_date[, damaged_quantity[, batch_number]]).
    The order stays open until every item is fully delivered or it is closed."""
    order = lock_open_order(order)
    entries = {}
    for item_id, values in received.items():
        good, expiry, *extra = values
        damaged = extra[0] if extra else 0
        batch_no = extra[1] if len(extra) > 1 else ""
        entries[item_id] = (good, expiry, damaged or 0, batch_no or "")
    if not any(good > 0 or damaged > 0 for good, _, damaged, _ in entries.values()):
        raise ValueError("Enter a quantity, or cancel the order instead.")

    receipt = GoodsReceipt.objects.create(order=order, received_by=user)
    for item in order.items.select_related("product"):
        good, expiry, damaged, batch_no = entries.get(item.pk, (0, None, 0, ""))
        if good <= 0 and damaged <= 0:
            continue
        remaining = item.quantity_ordered - item.quantity_received
        if good > remaining:
            raise ValueError(f"{item.product.name}: only {remaining:g} still to be delivered.")
        if good > 0:
            receive_stock(item.product, good, item.unit_cost, order.supplier, expiry,
                          batch_number=batch_no)
            item.quantity_received += good
            item.save(update_fields=["quantity_received"])
        GoodsReceiptItem.objects.create(
            receipt=receipt, item=item, quantity_good=good, quantity_damaged=damaged
        )

    if all(i.quantity_received >= i.quantity_ordered for i in order.items.all()):
        finish_order(order)


def finish_order(order):
    order.status = PurchaseOrder.Status.RECEIVED
    order.received_date = timezone.localdate()
    order.save(update_fields=["status", "received_date"])


@transaction.atomic
def close_order(order):
    """Accept what has arrived and stop waiting for the rest."""
    order = lock_open_order(order)
    if not order.receipts.exists():
        raise ValueError("Nothing has been received yet. Cancel the order instead.")
    finish_order(order)


@transaction.atomic
def cancel_order(order, by_supplier=False):
    order = lock_open_order(order)
    if order.receipts.exists():
        raise ValueError("Part of this order was received. Close the order instead.")
    order.status = PurchaseOrder.Status.CANCELLED
    order.cancelled_by_supplier = by_supplier
    order.save(update_fields=["status", "cancelled_by_supplier"])