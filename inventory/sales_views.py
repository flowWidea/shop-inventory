from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from .models import SalesRecord
from .sales_forms import SaleForm
from .services import record_sale
from .views import get_business


@login_required
def record_sale_view(request):
    business = get_business(request.user)
    if not business:
        return redirect("product_list")

    form = SaleForm(request.POST or None, business=business)
    if request.method == "POST" and form.is_valid():
        try:
            sale = record_sale(**form.cleaned_data)
        except ValueError as error:
            form.add_error("quantity", str(error))
        else:
            messages.success(
                request,
                f"Sold {sale.quantity} of {sale.product.name} for Rs {sale.total:.2f}.",
            )
            return redirect("record_sale")
    return render(request, "inventory/record_sale.html", {"form": form})


@login_required
def sales_list(request):
    business = get_business(request.user)
    if not business:
        return redirect("product_list")

    sales = SalesRecord.objects.filter(product__business=business).select_related(
        "product"
    )[:50]
    return render(request, "inventory/sales_list.html", {"sales": sales})