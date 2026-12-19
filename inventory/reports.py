"""Each report returns (title, headers, rows), shared by the page, CSV and PDF."""
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.utils import timezone
from fpdf import FPDF

from .models import StockMovement, Supplier
from .recommend import stocked_products
from .reliability import supplier_score

FONT = settings.BASE_DIR / "assets" / "NotoSansDevanagari.ttf"


def valuation(business):
    today = timezone.localdate()
    rows, total = [], Decimal("0")
    for product in stocked_products(business):
        value = sum(
            (b.quantity * b.unit_cost for b in product.batches.all()
             if not b.expiry_date or b.expiry_date >= today),
            Decimal("0"),
        )
        total += value
        rows.append([product.sku, product.name, product.category,
                     f"{product.stock or 0:.2f}", f"{value:.2f}"])
    rows.append(["", "Total", "", "", f"{total:.2f}"])
    return "Stock valuation", ["SKU", "Product", "Category", "Stock", "Value (Rs)"], rows


def movement(business, days=30):
    """Inventory turnover = cost of goods sold / average inventory at cost."""
    since = timezone.now() - timedelta(days=days)
    rows, total_cogs, total_average = [], Decimal("0"), Decimal("0")
    for product in stocked_products(business):
        closing = sum((b.quantity * b.unit_cost for b in product.batches.all()), Decimal("0"))
        moves = StockMovement.objects.filter(batch__product=product)
        net, cogs = Decimal("0"), Decimal("0")
        for move in moves.filter(created_at__gte=since).select_related("batch"):
            value = move.quantity * move.batch.unit_cost
            net += value
            if move.kind in (StockMovement.Kind.SALE, StockMovement.Kind.RETURN):
                cogs -= value
        average = (closing - net + closing) / 2  # (opening + closing) / 2
        total_cogs += cogs
        total_average += average
        if not moves.filter(created_at__lt=since).exists():
            status = f"Under {days} days of history"
        elif cogs:
            status = "Selling"
        else:
            status = "Dead stock" if closing else "No stock"
        rows.append([product.sku, product.name, *turnover(cogs, average, days), status])
    rows.append(["", "Total", *turnover(total_cogs, total_average, days), ""])
    return (f"Inventory turnover (last {days} days)",
            ["SKU", "Product", "COGS (Rs)", "Avg inventory (Rs)", "Turnover",
             "Annualised", "Days of inventory", "Status"], rows)


def turnover(cogs, average, days):
    ratio = cogs / average if average else None
    return [f"{cogs:.2f}", f"{average:.2f}",
            f"{ratio:.2f}" if ratio is not None else "-",
            f"{ratio * 365 / days:.2f}" if ratio is not None else "-",
            f"{days / ratio:.0f}" if ratio else "-"]


def suppliers(business):
    rows = []
    for supplier in Supplier.objects.filter(business=business):
        record = supplier_score(supplier)
        values = ([f"{record['on_time']}%", f"{record['fill']}%", record["score"]]
                  if record else ["-", "-", "No history"])
        rows.append([supplier.name, supplier.phone, *values])
    return ("Supplier performance",
            ["Supplier", "Phone", "On time", "Delivered", "Score"], rows)


REPORTS = {"valuation": valuation, "movement": movement, "suppliers": suppliers}


def make_pdf(title, subtitle, headers, rows):
    pdf = FPDF(orientation="L")
    for style in ("", "B"):
        pdf.add_font("Noto", style, FONT)
    pdf.set_text_shaping(True)  # joins Devanagari letters correctly
    pdf.add_page()
    pdf.set_font("Noto", "B", 16)
    pdf.cell(0, 10, title, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Noto", size=9)
    pdf.cell(0, 8, subtitle, new_x="LMARGIN", new_y="NEXT")
    with pdf.table() as table:
        for line in [headers, *rows]:
            row = table.row()
            for value in line:
                row.cell(str(value))
    return bytes(pdf.output())