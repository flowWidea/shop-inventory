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
from .business_settings import get_settings
from .forms import ReceiveStockForm, WriteOffForm
from .services import receive_stock, write_off




def get_business(user):
    """The shop a user owns, or the shop they are a team member of."""
    business = Business.objects.filter(owner=user).first()
    return business or Business.objects.filter(members__user=user).first()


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

    settings = get_settings(business)
    today = timezone.localdate()
    batches = list(
        StockBatch.objects.filter(
            product__business=business,
            quantity__gt=0,
            expiry_date__lte=today + timedelta(days=settings.expiry_far_days),
        )
        .select_related("product", "supplier")
        .order_by("expiry_date")
    )
    for batch in batches:
        days = (batch.expiry_date - today).days
        if days < 0:
            batch.tier, batch.badge = "Expired", "danger"
        elif days <= settings.expiry_near_days:
            batch.tier, batch.badge = f"{settings.expiry_near_days} days or less", "danger"
        elif days <= settings.expiry_mid_days:
            batch.tier, batch.badge = f"{settings.expiry_mid_days} days or less", "warning"
        else:
            batch.tier, batch.badge = f"{settings.expiry_far_days} days or less", "secondary"
    return render(
        request, "inventory/expiry_list.html", {"batches": batches, "today": today}
    )
    
@login_required
def write_off_view(request):
    business = get_business(request.user)
    if not business:
        return redirect("product_list")

    batch_id = request.GET.get("batch")
    initial = {"batch": batch_id, "kind": "ADJUST"}
    form = WriteOffForm(request.POST or None, business=business, initial=initial)
    if batch_id and batch_id.isdigit():
        batch = form.fields["batch"].queryset.filter(pk=batch_id).first()
        if batch and batch.expiry_date and batch.expiry_date < timezone.localdate():
            form.initial.update(kind="EXPIRED", quantity=batch.quantity)

    if request.method == "POST" and form.is_valid():
        try:
            movement = write_off(**form.cleaned_data)
        except ValueError as error:
            form.add_error(None, str(error))
        else:
            loss = -movement.quantity * movement.batch.unit_cost
            messages.success(request, f"Written off. Loss at cost: Rs {loss:.2f}.")
            return redirect("expiry_list")
    return render(request, "inventory/write_off.html", {"form": form})