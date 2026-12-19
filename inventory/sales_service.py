"""Multi-item sales: totals, VAT, numbering, cancellation."""
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone

from .business_settings import get_settings
from .models import Business, Product, Sale, StockBatch, StockMovement
from .services import record_sale

CENT = Decimal("0.01")


@transaction.atomic
def create_sale(business, user, lines, discount=Decimal("0"), payment=Sale.Payment.CASH):
    """lines: (product, quantity, unit_price). Every line is sold, or nothing is."""
    if not lines:
        raise ValueError("Add at least one product.")
    if len({p.pk for p, _, _ in lines}) != len(lines):
        raise ValueError("Each product can appear only once.")
    for product, quantity, price in lines:
        if product.business_id != business.pk:
            raise ValueError("Product belongs to another shop.")
        if quantity <= 0 or price < 0:
            raise ValueError(f"{product.name}: check the quantity and price.")
    subtotal = sum((q * p for _, q, p in lines), Decimal("0")).quantize(CENT)
    if not 0 <= discount <= subtotal:
        raise ValueError("The discount cannot be more than the subtotal.")
    rate = get_settings(business).vat_rate
    vat = ((subtotal - discount) * rate / 100).quantize(CENT, ROUND_HALF_UP)

    Business.objects.select_for_update().get(pk=business.pk)  # one number at a time
    number = f"S-{Sale.objects.filter(business=business).count() + 1:05d}"
    invoice = Sale.objects.create(
        business=business, number=number, sold_by=user, payment_method=payment,
        subtotal=subtotal, discount=discount, vat_rate=rate, vat_amount=vat,
        total=subtotal - discount + vat,
    )
    for product, quantity, price in sorted(lines, key=lambda line: line[0].pk):
        try:
            record_sale(product, quantity, price, invoice=invoice)
        except ValueError as problem:
            raise ValueError(f"{product.name}: {problem}")
    return invoice


@transaction.atomic
def cancel_sale(invoice, user):
    """Put every item back into the batch it came from."""
    invoice = Sale.objects.select_for_update().get(pk=invoice.pk)
    if invoice.status != Sale.Status.COMPLETED:
        raise ValueError("This sale is already cancelled.")
    for line in invoice.lines.all():
        Product.objects.select_for_update().get(pk=line.product_id)
        for move in line.movements.filter(kind=StockMovement.Kind.SALE):
            batch = StockBatch.objects.select_for_update().get(pk=move.batch_id)
            batch.quantity -= move.quantity  # the move is negative
            batch.save(update_fields=["quantity"])
            StockMovement.objects.create(
                batch=batch, sale=line, kind=StockMovement.Kind.RETURN,
                quantity=-move.quantity, note=f"Cancelled sale {invoice.number}",
            )
        line.cancelled = True
        line.save(update_fields=["cancelled"])
    invoice.status = Sale.Status.CANCELLED
    invoice.cancelled_at, invoice.cancelled_by = timezone.now(), user
    invoice.save(update_fields=["status", "cancelled_at", "cancelled_by"])
    return invoice