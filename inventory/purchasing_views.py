from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import PurchaseOrder, Supplier, SupplierProduct
from .purchasing import cancel_order, close_order, create_order, receive_order
from .purchasing_forms import (
    OrderForm,
    OrderLineFormSet,
    PriceForm,
    ReceiveLineForm,
    SupplierForm,
)
from .views import get_business
from .reliability import supplier_score


def shop_required(view):
    """Require login and a shop, then pass the shop to the view."""

    @login_required
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        business = get_business(request.user)
        if not business:
            return redirect("product_list")
        return view(request, business, *args, **kwargs)

    return wrapper


@shop_required
def supplier_list(request, business):
    suppliers = Supplier.objects.filter(business=business)
    rows = [(supplier, supplier_score(supplier)) for supplier in suppliers]
    return render(request, "inventory/supplier_list.html", {"rows": rows})


@shop_required
def supplier_add(request, business):
    form = SupplierForm(request.POST or None, business=business)
    if request.method == "POST" and form.is_valid():
        supplier = form.save()
        messages.success(request, f"Saved {supplier.name}.")
        return redirect("supplier_detail", pk=supplier.pk)
    return render(
        request,
        "inventory/product_form.html",
        {"form": form, "title": "Add supplier"},
    )


@shop_required
def supplier_detail(request, business, pk):
    supplier = get_object_or_404(Supplier, pk=pk, business=business)
    form = PriceForm(request.POST or None, business=business)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        SupplierProduct.objects.update_or_create(
            supplier=supplier,
            product=data["product"],
            defaults={
                "price": data["price"],
                "lead_time_days": data["lead_time_days"],
            },
        )
        messages.success(request, "Price saved.")
        return redirect("supplier_detail", pk=supplier.pk)
    prices = supplier.prices.select_related("product").order_by("product__name")
    return render(
        request,
        "inventory/supplier_detail.html",
        {
            "supplier": supplier,
            "prices": prices,
            "form": form,
            "score": supplier_score(supplier),
        },
    )
    


@shop_required
def order_list(request, business):
    orders = (
        PurchaseOrder.objects.filter(business=business)
        .select_related("supplier")
        .prefetch_related("items")
    )
    return render(request, "inventory/order_list.html", {"orders": orders})


def build_lines(formset, supplier):
    """Turn filled rows into order lines, using saved prices for blank costs."""
    lines, seen = [], set()
    for row in formset:
        data = row.cleaned_data
        if not data:
            continue
        product, cost = data["product"], data["unit_cost"]
        if product.pk in seen:
            raise ValueError(f"{product.name} is listed twice.")
        seen.add(product.pk)
        if cost is None:
            saved = SupplierProduct.objects.filter(
                supplier=supplier, product=product
            ).first()
            if not saved:
                raise ValueError(f"Enter a unit cost for {product.name}.")
            cost = saved.price
        lines.append((product, data["quantity"], cost))
    return lines


@shop_required
def order_create(request, business):
    data = request.POST or None
    form = OrderForm(data, business=business)
    formset = OrderLineFormSet(data, form_kwargs={"business": business})
    error = ""

    if request.method == "POST" and form.is_valid() and formset.is_valid():
        supplier = form.cleaned_data["supplier"]

        try:
            lines = build_lines(formset, supplier)
            order = create_order(business, supplier, lines)

        except ValueError as problem:
            error = str(problem)

        else:
            messages.success(request, f"Order #{order.pk} created.")
            return redirect("order_detail", pk=order.pk)

    saved = {}

    for sp in SupplierProduct.objects.filter(supplier__business=business):
        saved.setdefault(sp.supplier_id, {})[sp.product_id] = float(sp.price)

    return render(
        request,
        "inventory/order_create.html",
        {
            "form": form,
            "formset": formset,
            "error": error,
            "saved": saved,
        },
    )


@shop_required
def order_detail(request, business, pk):
    order = get_object_or_404(PurchaseOrder, pk=pk, business=business)
    items = list(order.items.select_related("product"))
    data = request.POST or None
    rows = [
        (
            item,
            ReceiveLineForm(
                data,
                prefix=str(item.pk),
                initial={"quantity": max(item.quantity_ordered - item.quantity_received, 0)},
            ),
        )
        for item in items
    ]
    error = ""
    is_open = order.status == PurchaseOrder.Status.ORDERED
    if request.method == "POST" and is_open:
        if all([row.is_valid() for _, row in rows]):
            received = {
                                item.pk: (
                    row.cleaned_data["quantity"],
                    row.cleaned_data["expiry_date"],
                    row.cleaned_data["damaged"] or 0,
                    row.cleaned_data["batch_number"],
                )
                for item, row in rows
            }
            try:
                receive_order(order, received, request.user)
            except ValueError as problem:
                error = str(problem)
            else:
                messages.success(request, "Delivery recorded.")
                return redirect("order_detail", pk=order.pk)
    return render(
    request,
    "inventory/order_detail.html",
    {
        "order": order,
        "rows": rows,
        "is_open": is_open,
        "error": error,
        "receipts": order.receipts.prefetch_related("items__item__product"),
    },
)


@require_POST
@shop_required
def order_cancel(request, business, pk):
    order = get_object_or_404(PurchaseOrder, pk=pk, business=business)
    try:
            cancel_order(order, by_supplier="by_supplier" in request.POST)
    except ValueError as problem:
        messages.error(request, str(problem))
    else:
        messages.success(request, f"Order #{order.pk} cancelled.")
    return redirect("order_detail", pk=order.pk)




@require_POST
@shop_required
def order_close(request, business, pk):
    order = get_object_or_404(PurchaseOrder, pk=pk, business=business)
    try:
        close_order(order)
    except ValueError as problem:
        messages.error(request, str(problem))
    else:
        messages.success(request, f"Order #{order.pk} closed with what was delivered.")
    return redirect("order_detail", pk=order.pk)