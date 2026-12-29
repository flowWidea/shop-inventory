from datetime import timedelta
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from .models import Product, SalesRecord, StockBatch, StockMovement


@transaction.atomic
def receive_stock(product, quantity, unit_cost, supplier=None, expiry_date=None,
                  batch_number="", manufactured_on=None):

    if quantity <= 0:
        raise ValueError("Quantity must be more than zero.")

    if supplier and supplier.business_id != product.business_id:
        raise ValueError("Supplier belongs to another shop.")
    if expiry_date is None and product.shelf_life_days:
        # Perishable food: the use-by date follows from the shelf life set on the product.
        expiry_date = timezone.localdate() + timedelta(days=product.shelf_life_days)

    batch = StockBatch.objects.create(
        product=product,
        supplier=supplier,
        quantity=quantity,
        unit_cost=unit_cost,
        expiry_date=expiry_date,
        batch_number=batch_number,
        manufactured_on=manufactured_on,
    )

    StockMovement.objects.create(
        batch=batch,
        kind=StockMovement.Kind.IN,
        quantity=quantity,
        note="Stock received",
    )

    return batch


@transaction.atomic
def record_sale(product, quantity, unit_price, invoice=None):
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
        product=product, quantity=quantity, unit_price=unit_price, invoice=invoice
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

@transaction.atomic
def write_off(batch, quantity, kind, note=""):
    """Remove expired, damaged or missing stock from one batch."""
    if kind not in (StockMovement.Kind.EXPIRED, StockMovement.Kind.ADJUST):
        raise ValueError("Choose a valid reason.")
    if quantity <= 0:
        raise ValueError("Quantity must be more than zero.")

    # Same lock as record_sale, so a sale and a write-off cannot overlap.
    Product.objects.select_for_update().get(pk=batch.product_id)
    batch = StockBatch.objects.get(pk=batch.pk)

    if kind == StockMovement.Kind.EXPIRED and (
        batch.expiry_date is None or batch.expiry_date >= timezone.localdate()
    ):
        raise ValueError("This batch has not expired yet.")
    if quantity > batch.quantity:
        raise ValueError(f"Only {batch.quantity} is left in this batch.")

    batch.quantity -= quantity
    batch.save(update_fields=["quantity"])
    return StockMovement.objects.create(
        batch=batch, kind=kind, quantity=-quantity, note=note
    )