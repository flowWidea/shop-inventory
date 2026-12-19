from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import redirect, render

from .models import Business, RecommendationLog
from .purchasing import create_order
from .recommend import suggestions
from .views import get_business

def explain(group):
    lines = []
    for line in group["lines"]:
        product, plan, best = line["product"], line["plan"], line["best"]
        lines.append(
            f"{product.name}: order {plan['order']} {product.unit} at Rs {best['offer'].price} each "
            f"(supplier score {best['score']}). Average demand {plan['average']} a day, "
            f"about {plan['days_left']} days of stock left, reorder point {plan['point']}.")
    return "\n".join(lines)


@login_required
def history_page(request):
    business = get_business(request.user)
    if not business:
        return redirect("product_list")
    entries = RecommendationLog.objects.filter(business=business).select_related("approved_by")[:50]
    return render(request, "inventory/suggestion_history.html", {"entries": entries})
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
            RecommendationLog.objects.create(
                business=business, approved_by=request.user, order=order,
                supplier_name=group["supplier"].name, explanation=explain(group))
        messages.success(request, f"Order #{order.pk} created.")
        return redirect("order_detail", pk=order.pk)
    groups, unpriced = suggestions(business)
    return render(request, "inventory/suggestions.html",
                  {"groups": groups.values(), "unpriced": unpriced})