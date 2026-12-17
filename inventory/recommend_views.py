from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import redirect, render

from .models import Business
from .purchasing import create_order
from .recommend import suggestions
from .views import get_business


@login_required
def suggestion_page(request):
    business = get_business(request.user)
    if not business:
        return redirect("product_list")
    if request.method == "POST":
        with transaction.atomic():
            # Lock the shop so a double click cannot create two orders.
            Business.objects.select_for_update().get(pk=business.pk)
            groups, _ = suggestions(business)
            chosen = request.POST.get("supplier", "")
            group = groups.get(int(chosen)) if chosen.isdecimal() else None
            if not group:
                messages.error(request, "That suggestion is no longer current.")
                return redirect("suggestions")
            order = create_order(business, group["supplier"], [
                (line["product"], line["plan"]["order"], line["best"]["offer"].price)
                for line in group["lines"]
            ])
        messages.success(request, f"Order #{order.pk} created.")
        return redirect("order_detail", pk=order.pk)
    groups, unpriced = suggestions(business)
    return render(request, "inventory/suggestions.html",
                  {"groups": groups.values(), "unpriced": unpriced})