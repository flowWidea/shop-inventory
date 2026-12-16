from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from .models import Business, Product


@login_required
def product_list(request):
    business = Business.objects.filter(owner=request.user).first()
    products = Product.objects.filter(business=business) if business else []
    return render(
        request,
        "inventory/product_list.html",
        {"business": business, "products": products},
    )
