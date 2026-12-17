"""Each report returns (title, headers, rows), shared by the page, CSV and PDF."""
from datetime import timedelta
from decimal import Decimal

from django.db.models import Sum
from django.utils import timezone
from fpdf import FPDF

from .models import SalesRecord, StockBatch, Supplier
from .recommend import stocked_products
from .reliability import supplier_score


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


def movement(business):
    """Sold in 30 days compared with stock held now."""
    since = timezone.now() - timedelta(days=30)
    sold = dict(
        SalesRecord.objects.filter(product__business=business, sold_at__gte=since)
        .values_list("product_id").annotate(n=Sum("quantity")).order_by()
    )
    rows = []
    for product in stocked_products(business):
        stock, units = product.stock or Decimal("0"), sold.get(product.pk, Decimal("0"))
        turnover = f"{units / stock:.2f}" if stock else "-"
        status = "Dead stock" if stock and not units else "Selling" if units else "No stock"
        rows.append([product.sku, product.name, f"{units:.2f}", f"{stock:.2f}",
                     turnover, status])
    return ("Turnover and dead stock (30 days)",
            ["SKU", "Product", "Sold", "Stock", "Sold / stock", "Status"], rows)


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


def latin(value):
    """The built-in PDF font cannot draw Devanagari, so such letters become '?'."""
    return str(value).encode("latin-1", "replace").decode("latin-1")


def make_pdf(title, subtitle, headers, rows):
    pdf = FPDF(orientation="L")
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, latin(title), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", size=10)
    pdf.cell(0, 8, latin(subtitle), new_x="LMARGIN", new_y="NEXT")
    with pdf.table() as table:
        for line in [headers, *rows]:
            row = table.row()
            for value in line:
                row.cell(latin(value))
    return bytes(pdf.output())