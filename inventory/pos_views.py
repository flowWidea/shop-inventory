from datetime import datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, DecimalField, F, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .business_settings import get_settings
from .models import Product, Sale, SalesRecord
from .report_views import download
from .reports import make_pdf
from .sales_forms import SaleHeaderForm, SaleLineFormSet
from .sales_service import cancel_sale, create_sale
from .views import get_business


def default_price(product):
    if product.selling_price:
        return product.selling_price
    last = product.sales.filter(cancelled=False).values_list("unit_price", flat=True).first()
    return last or Decimal("0")


def read_lines(formset):
    lines, seen = [], set()
    for row in formset:
        data = row.cleaned_data
        if not data:
            continue
        product, price = data["product"], data["unit_price"]
        if product.pk in seen:
            raise ValueError(f"{product.name} is listed twice. Put it on one row.")
        seen.add(product.pk)
        if price is None:
            price = default_price(product)
            if not price:
                raise ValueError(f"Enter a price for {product.name}, or set its selling price.")
        lines.append((product, data["quantity"], price))
    return lines

def read_discount(header, lines):
    """The discount in rupees, whether it was typed as Rs or as a percentage."""
    value = header.cleaned_data["discount"] or Decimal("0")
    if header.cleaned_data.get("discount_type") == "percent":
        if value > 100:
            raise ValueError("A percentage discount cannot be more than 100.")
        subtotal = sum((q * p for _, q, p in lines), Decimal("0"))
        value = (subtotal * value / 100).quantize(Decimal("0.01"), ROUND_HALF_UP)
    return value


@login_required
def sale_new(request):
    business = get_business(request.user)
    if not business:
        return redirect("product_list")
    data = request.POST or None
    header = SaleHeaderForm(data)
    formset = SaleLineFormSet(data, form_kwargs={"business": business})
    chosen = request.GET.get("product", "")
    if data is None and chosen.isdecimal() and Product.objects.filter(pk=chosen, business=business).exists():
        formset.forms[0].initial = {"product": int(chosen), "quantity": 1}  # opened from the product list
    error = ""
    if request.method == "POST" and header.is_valid() and formset.is_valid():
        try:
            lines = read_lines(formset)
            invoice = create_sale(
                business, request.user, lines,
                read_discount(header, lines),
                header.cleaned_data["payment_method"],
            )
        except ValueError as problem:
            error = str(problem)
        else:
            messages.success(request, f"Sale {invoice.number} recorded.")
            return redirect("sale_receipt", pk=invoice.pk)
        sellable = Q(batches__expiry_date__isnull=True) | Q(
        batches__expiry_date__gte=timezone.localdate()
    )
        
        
    sellable = Q(batches__expiry_date__isnull=True) | Q(
    batches__expiry_date__gte=timezone.localdate()
    )

    products = list(
        Product.objects.filter(business=business).annotate(
            stock=Coalesce(
                Sum("batches__quantity", filter=sellable),
                Value(Decimal("0")),
                output_field=DecimalField(max_digits=12, decimal_places=2),
            )
        )
    )

    prices = {p.pk: float(default_price(p)) for p in products}

    stock = {
        p.pk: {"qty": float(p.stock), "unit": p.unit}
        for p in products
    }

    return render(request, "inventory/sale_new.html", {
        "header": header,
        "formset": formset,
        "error": error,
        "prices": prices,
        "stock": stock,
        "vat_rate": float(get_settings(business).vat_rate),
    })


def own_sale(request, pk):
    return get_object_or_404(Sale, pk=pk, business=get_business(request.user))


@login_required
def receipt(request, pk):
    invoice = own_sale(request, pk)
    return render(request, "inventory/receipt.html", {
        "sale": invoice, "lines": invoice.lines.select_related("product"),
        "shop": get_settings(invoice.business),
    })


@login_required
def receipt_pdf(request, pk):
    invoice = own_sale(request, pk)
    shop = get_settings(invoice.business)
    rows = [[l.product.name, l.quantity, l.unit_price, f"{l.total:.2f}"]
            for l in invoice.lines.select_related("product")]
    rows += [["Subtotal", "", "", f"{invoice.subtotal:.2f}"],
             ["Discount", "", "", f"{invoice.discount:.2f}"],
             [f"VAT {invoice.vat_rate}%", "", "", f"{invoice.vat_amount:.2f}"],
             ["Total", "", "", f"{invoice.total:.2f}"]]
    subtitle = (f"{invoice.business.name}. PAN/VAT {shop.pan_vat_number or 'not set'}. "
                f"{timezone.localtime(invoice.created_at):%Y-%m-%d %H:%M}. "
                f"{invoice.get_payment_method_display()}. {invoice.get_status_display()}.")
    pdf = make_pdf(f"Receipt {invoice.number}", subtitle,
                   ["Item", "Quantity", "Price", "Amount"], rows)
    return download(pdf, "application/pdf", f"receipt-{invoice.number}.pdf")


@require_POST
@login_required
def sale_cancel(request, pk):
    invoice = own_sale(request, pk)
    try:
        cancel_sale(invoice, request.user)
    except ValueError as problem:
        messages.error(request, str(problem))
    else:
        messages.success(request, f"Sale {invoice.number} cancelled and stock returned.")
    return redirect("sale_receipt", pk=invoice.pk)


@login_required
def sales_page(request):
    business = get_business(request.user)
    if not business:
        return redirect("product_list")
    done = Sale.objects.filter(business=business, status=Sale.Status.COMPLETED)
    midnight = timezone.make_aware(datetime.combine(timezone.localdate(), time.min))

    def total(since):
        return done.filter(created_at__gte=since).aggregate(t=Sum("total"))["t"] or 0

    month = timezone.now() - timedelta(days=30)
    best = (SalesRecord.objects.filter(product__business=business, cancelled=False, sold_at__gte=month)
            .values("product__name").annotate(units=Sum("quantity")).order_by("-units")[:5])
    staff = (done.filter(created_at__gte=month).values("sold_by__username")
             .annotate(count=Count("pk"), amount=Sum("total")).order_by("-amount"))
    return render(request, "inventory/sales_list.html", {
        "sales": Sale.objects.filter(business=business).select_related("sold_by")[:50],
        "legacy": SalesRecord.objects.filter(product__business=business, invoice=None)
                  .select_related("product")[:20],
        "today": total(midnight), "week": total(timezone.now() - timedelta(days=7)),
        "month": total(month), "best": best, "staff": staff,
    })