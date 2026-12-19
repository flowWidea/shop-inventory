from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from .forecasting import (MIN_DAYS, Z, accuracy, backtest, backtest_rows, daily_demand,
                          demand_ahead, forecast, weekly)
from .recommend import plan_for, stocked_products
from .views import get_business


@login_required
def forecast_page(request):
    business = get_business(request.user)
    if not business:
        return redirect("product_list")
    service = request.GET.get("service", "95")
    service = service if service in Z else "95"
    products = list(stocked_products(business))
    rows = []
    for product in products:
        plan, _, lead = plan_for(product, service)
        price = product.sales.values_list("unit_price", flat=True).first() or 0
        risk = plan["shortfall"] * float(price) if plan else 0
        daily = daily_demand(product)
        rows.append({"product": product, "lead": lead, "plan": plan, "risk": risk,
                     "d7": demand_ahead(daily, 7), "d30": demand_ahead(daily, 30)})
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
    chart, error, comparison, hit = None, None, [], None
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
            comparison = backtest_rows(weeks)
            hit = accuracy(comparison)
    return render(request, "inventory/forecast.html", {
    "products": products,
    "rows": rows,
    "chosen": chosen,
    "chart": chart,
    "error": error,
    "service": service,
    "comparison": comparison,
    "accuracy": hit,
})