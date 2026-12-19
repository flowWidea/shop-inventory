from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render

from .models import Product
from .product_forms import ProductForm
from .views import get_business


@login_required
def product_edit(request, pk=None):
    """Add a product when pk is None, otherwise edit that product."""
    business = get_business(request.user)
    if not business:
        return redirect("product_list")

    product = get_object_or_404(Product, pk=pk, business=business) if pk else None
    form = ProductForm(
    request.POST or None,
    request.FILES or None,
    instance=product,
    business=business
)
    if request.method == "POST" and form.is_valid():
        saved = form.save()
        messages.success(request, f"Saved {saved.name}.")
        return redirect("product_list")

    title = "Edit product" if pk else "Add product"
    return render(
        request, "inventory/product_form.html", {"form": form, "title": title}
    )