from django.contrib.auth.decorators import login_required
from django.db.models import Q, Sum
from django.shortcuts import redirect, render
from django.utils import timezone

from .forecasting import MIN_DAYS, Z, backtest, daily_demand, forecast, reorder_plan, weekly
from .models import Product, PurchaseOrder, PurchaseOrderItem
from .views import get_business


@login_required
def forecast_page(request):
    business = get_business(request.user)
    if not business:
        return redirect("product_list")
    service = request.GET.get("service", "95")
    service = service if service in Z else "95"
    sellable = Q(batches__expiry_date__isnull=True) | Q(
        batches__expiry_date__gte=timezone.localdate()
    )
    products = list(
        Product.objects.filter(business=business)
        .annotate(stock=Sum("batches__quantity", filter=sellable))
        .order_by("name")
    )
    rows = []
    for product in products:
        lead = min(
            product.supplier_prices.values_list("lead_time_days", flat=True), default=3
        )
        on_order = PurchaseOrderItem.objects.filter(
            product=product, order__status=PurchaseOrder.Status.ORDERED
        ).aggregate(n=Sum("quantity_ordered"))["n"]
        plan = reorder_plan(
            daily_demand(product), lead, float(product.stock or 0),
            float(on_order or 0), service,
        )
        price = product.sales.values_list("unit_price", flat=True).first() or 0
        risk = plan["shortfall"] * float(price) if plan else 0
        rows.append({"product": product, "lead": lead, "plan": plan, "risk": risk})
    rows.sort(key=lambda r: (
        r["plan"] is None,
        not (r["plan"] and r["plan"]["at_risk"]),
        -r["risk"],
        r["plan"]["days_left"] if r["plan"] else 0,
    ))

    chosen = next(
        (p for p in products if str(p.pk) == request.GET.get("product")),
        rows[0]["product"] if rows else None,
    )
    chart, error = None, None
    if chosen:
        daily = daily_demand(chosen)
        weeks = weekly(daily)
        if len(daily) >= MIN_DAYS:
            future = forecast(weeks)
            gap = [None] * len(weeks)
            chart = {
                "labels": [f"Week {i - len(weeks)}" for i in range(len(weeks))]
                + [f"Next {i}" for i in range(1, 5)],
                "actual": weeks + [None] * 4,
                "value": gap + [f[0] for f in future],
                "low": gap + [f[1] for f in future],
                "high": gap + [f[2] for f in future],
            }
            error = backtest(weeks)
    return render(request, "inventory/forecast.html", {
        "rows": rows, "chosen": chosen, "chart": chart, "error": error, "service": service,
    })