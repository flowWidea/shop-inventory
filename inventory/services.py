from django.db import transaction

from .models import StockBatch, StockMovement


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