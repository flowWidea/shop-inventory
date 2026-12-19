
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from .models import SalesRecord
from .views import get_business




@login_required
def sales_list(request):
    business = get_business(request.user)
    if not business:
        return redirect("product_list")

    sales = SalesRecord.objects.filter(product__business=business).select_related(
        "product"
    )[:50]
    return render(request, "inventory/sales_list.html", {"sales": sales})