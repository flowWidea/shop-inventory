"""Sales and gross profit for a date range. Gross profit is before operating expenses."""
from decimal import Decimal

from django.db.models import Count, DecimalField, F, Sum

from .models import Sale, SalesRecord, StockMovement

MONEY = DecimalField(max_digits=16, decimal_places=2)


def sales_profit(business, start, end):
    """Figures for start (included) to end (excluded), as Decimals."""
    done = Sale.objects.filter(business=business, status=Sale.Status.COMPLETED,
                               created_at__date__gte=start, created_at__date__lt=end)
    totals = done.aggregate(sub=Sum("subtotal"), disc=Sum("discount"), vat=Sum("vat_amount"),
                            total=Sum("total"), n=Count("pk"))
    legacy = SalesRecord.objects.filter(
        product__business=business, cancelled=False, invoice=None,
        sold_at__date__gte=start, sold_at__date__lt=end,
    ).aggregate(t=Sum(F("quantity") * F("unit_price"), output_field=MONEY))["t"] or Decimal("0")
    moves = StockMovement.objects.filter(batch__product__business=business,
                                         created_at__date__gte=start, created_at__date__lt=end)

    def cost(kinds):
        return moves.filter(kind__in=kinds).aggregate(
            t=Sum(F("quantity") * F("batch__unit_cost"), output_field=MONEY))["t"] or Decimal("0")

    net_sales = (totals["sub"] or 0) - (totals["disc"] or 0) + legacy
    cogs = -cost(["SALE", "RETURN"])
    return {
        "receipts": totals["n"], "sales_incl_vat": (totals["total"] or 0) + legacy,
        "vat": totals["vat"] or Decimal("0"), "net_sales": net_sales, "cogs": cogs,
        "gross_profit": net_sales - cogs, "stock_bought": cost(["IN"]),
    }