import csv

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .data_io import ImportErrors, import_products
from .models import PurchaseOrder
from .reports import REPORTS, make_pdf
from .views import get_business


def download(content, content_type, filename):
    response = HttpResponse(content, content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


def safe(value):
    """Stop spreadsheet programs from running a cell as a formula."""
    text = str(value)
    return "'" + text if text[:1] in ("=", "+", "@") else text


@login_required
def report_page(request, kind="valuation"):
    business = get_business(request.user)
    if not business:
        return redirect("product_list")
    if kind not in REPORTS:
        raise Http404
    title, headers, rows = REPORTS[kind](business)
    today = timezone.localdate()
    export = request.GET.get("export")
    if export == "csv":
        response = download("", "text/csv; charset=utf-8", f"{kind}-{today}.csv")
        response.write("\ufeff")  # lets Excel read UTF-8
        csv.writer(response).writerows(
            [[safe(v) for v in row] for row in [headers, *rows]])
        return response
    if export == "pdf":
        pdf = make_pdf(title, f"{business.name}, {today}", headers, rows)
        return download(pdf, "application/pdf", f"{kind}-{today}.pdf")
    return render(request, "inventory/report.html",
                  {"kind": kind, "title": title, "headers": headers, "rows": rows})


@login_required
def import_page(request):
    business = get_business(request.user)
    if not business:
        return redirect("product_list")
    errors = []
    if request.method == "POST":
        upload = request.FILES.get("file")
        if not upload or upload.size > 1_000_000:
            errors = ["Choose a CSV file smaller than 1 MB."]
        else:
            try:
                added, updated = import_products(business, upload.read())
            except ImportErrors as problem:
                errors = problem.errors
            else:
                messages.success(request, f"Added {added}, updated {updated} products.")
                return redirect("product_list")
    return render(request, "inventory/import.html", {"errors": errors})


@login_required
def order_pdf(request, pk):
    order = get_object_or_404(PurchaseOrder, pk=pk, business=get_business(request.user))
    rows = [
        [i.product.name, f"{i.quantity_ordered} {i.product.unit}", i.unit_cost,
         f"{i.quantity_ordered * i.unit_cost:.2f}"]
        for i in order.items.select_related("product")
    ]
    rows.append(["Total", "", "", f"{order.total:.2f}"])
    subtitle = (f"From {order.business.name} to {order.supplier.name}. "
                f"Expected {order.expected_date}. {order.get_status_display()}.")
    pdf = make_pdf(f"Purchase order #{order.pk}", subtitle,
                   ["Product", "Quantity", "Unit cost (Rs)", "Amount (Rs)"], rows)
    return download(pdf, "application/pdf", f"order-{order.pk}.pdf")