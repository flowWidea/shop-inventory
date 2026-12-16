from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from .models import Product, SalesRecord, StockBatch, StockMovement


@transaction.atomic
def receive_stock(product, quantity, unit_cost, supplier=None, expiry_date=None):
    """Create a batch and its ledger entry together, or neither."""
    if quantity <= 0:
        raise ValueError("Quantity must be more than zero.")
    if supplier and supplier.business_id != product.business_id:
        raise ValueError("Supplier belongs to another shop.")

    batch = StockBatch.objects.create(
        product=product,
        supplier=supplier,
        quantity=quantity,
        unit_cost=unit_cost,
        expiry_date=expiry_date,
    )
    StockMovement.objects.create(
        batch=batch, kind=StockMovement.Kind.IN, quantity=quantity
    )
    return batch


@transaction.atomic
def record_sale(product, quantity, unit_price):
    """Sell from the earliest-expiring batches first. All or nothing."""
    if quantity <= 0:
        raise ValueError("Quantity must be more than zero.")

    # Lock the product row so two sales of it cannot run at the same time.
    Product.objects.select_for_update().get(pk=product.pk)

    batches = list(
        StockBatch.objects.filter(
            Q(expiry_date__isnull=True) | Q(expiry_date__gte=timezone.localdate()),
            product=product,
            quantity__gt=0,
        ).order_by(F("expiry_date").asc(nulls_last=True), "received_at", "pk")
    )
    available = sum(batch.quantity for batch in batches)
    if quantity > available:
        raise ValueError(f"Not enough stock. Only {available} can be sold.")

    sale = SalesRecord.objects.create(
        product=product, quantity=quantity, unit_price=unit_price
    )
    remaining = quantity
    for batch in batches:
        taken = min(batch.quantity, remaining)
        batch.quantity -= taken
        batch.save(update_fields=["quantity"])
        StockMovement.objects.create(
            batch=batch, sale=sale, kind=StockMovement.Kind.SALE, quantity=-taken
        )
        remaining -= taken
        if remaining == 0:
            break
    return sale