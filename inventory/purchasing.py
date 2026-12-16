from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .models import PurchaseOrder, PurchaseOrderItem, SupplierProduct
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
    return order


def lock_open_order(order):
    """Lock the order so it cannot be received or cancelled twice."""
    locked = PurchaseOrder.objects.select_for_update().get(pk=order.pk)
    if locked.status != PurchaseOrder.Status.ORDERED:
        raise ValueError("This order is already closed.")
    return locked


@transaction.atomic
def receive_order(order, received):
    """received maps item id to (quantity, expiry_date)."""
    order = lock_open_order(order)
    if not any(quantity > 0 for quantity, _ in received.values()):
        raise ValueError("Enter a quantity, or cancel the order instead.")

    for item in order.items.select_related("product"):
        quantity, expiry_date = received.get(item.pk, (0, None))
        if quantity <= 0:
            continue
        if quantity > item.quantity_ordered:
            raise ValueError(
                f"{item.product.name}: you ordered only {item.quantity_ordered}."
            )
        receive_stock(
            item.product, quantity, item.unit_cost, order.supplier, expiry_date
        )
        item.quantity_received = quantity
        item.save(update_fields=["quantity_received"])

    order.status = PurchaseOrder.Status.RECEIVED
    order.received_date = timezone.localdate()
    order.save(update_fields=["status", "received_date"])


@transaction.atomic
def cancel_order(order, by_supplier=False):
    order = lock_open_order(order)
    order.status = PurchaseOrder.Status.CANCELLED
    order.cancelled_by_supplier = by_supplier
    order.save(update_fields=["status", "cancelled_by_supplier"])