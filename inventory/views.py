from datetime import timedelta
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import DecimalField, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.shortcuts import redirect, render
from django.utils import timezone

from .forms import ReceiveStockForm
from .models import Business, Product, StockBatch
from .services import receive_stock

EXPIRY_WARNING_DAYS = 30


def get_business(user):
    return Business.objects.filter(owner=user).first()


@login_required
def product_list(request):
    business = get_business(request.user)
    products = []
    if business:
        sellable = Q(batches__expiry_date__isnull=True) | Q(
            batches__expiry_date__gte=timezone.localdate()
        )
        products = (
            Product.objects.filter(business=business)
            .annotate(
                stock=Coalesce(
                    Sum("batches__quantity", filter=sellable),
                    Value(Decimal("0")),
                    output_field=DecimalField(max_digits=12, decimal_places=2),
                )
            )
            .order_by("name")
        )
    return render(
        request,
        "inventory/product_list.html",
        {"business": business, "products": products},
    )


@login_required
def receive_stock_view(request):
    business = get_business(request.user)
    if not business:
        return redirect("product_list")

    form = ReceiveStockForm(request.POST or None, business=business)
    if request.method == "POST" and form.is_valid():
        batch = receive_stock(**form.cleaned_data)
        messages.success(
            request, f"Added {batch.quantity} of {batch.product.name} to stock."
        )
        return redirect("product_list")
    return render(request, "inventory/receive_stock.html", {"form": form})


@login_required
def expiry_list(request):
    business = get_business(request.user)
    if not business:
        return redirect("product_list")

    today = timezone.localdate()
    batches = (
        StockBatch.objects.filter(
            product__business=business,
            quantity__gt=0,
            expiry_date__lte=today + timedelta(days=EXPIRY_WARNING_DAYS),
        )
        .select_related("product", "supplier")
        .order_by("expiry_date")
    )
    return render(
        request, "inventory/expiry_list.html", {"batches": batches, "today": today}
    )