"""Alerts, anomaly rules and plain-language insights, computed from live data."""
from datetime import timedelta
from statistics import mean, stdev

from django.utils import timezone

from .forecasting import daily_demand, forecast, weekly
from .models import PurchaseOrder, StockMovement, Supplier
from .recommend import plan_for, stocked_products

OVERSTOCK_DAYS = 90  # more than this many days of stock counts as overstock

ORDER = {"High": 0, "Medium": 1, "Low": 2}


def demand_anomalies(daily):
    """Compare the last 14 days with the 28 days before them."""
    if len(daily) < 42:
        return []
    base, recent, found = daily[-42:-14], daily[-14:], []
    limit = mean(base) + 3 * max(stdev(base), 1)
    today = timezone.localdate()
    for index, sold in enumerate(recent):
        if sold > limit:
            day = today - timedelta(days=14 - index)
            found.append(f"sales spiked to {sold:g} on {day:%d %b} (usual {mean(base):.1f} a day)")
    weekly_usual = mean(base) * 7
    if weekly_usual >= 7 and sum(daily[-7:]) < weekly_usual / 2:
        found.append(f"sales fell to {sum(daily[-7:]):g} this week (usual {weekly_usual:.0f})")
    return found


def build_report(business):
    """Return (alerts, insights). Alerts are sorted by severity, then money at risk."""
    today = timezone.localdate()
    alerts, insights = [], []

    def alert(level, kind, text, value=0):
        alerts.append({"level": level, "kind": kind, "text": text, "value": value})

    for product in stocked_products(business):
        daily = daily_demand(product)
        plan, _, lead = plan_for(product)
        if plan and plan["at_risk"]:
            price = product.sales.values_list("unit_price", flat=True).first() or 0
            urgent = plan["days_left"] < lead
            alert("High" if urgent else "Medium", "Stockout risk",
                  f"{product.name}: about {plan['days_left']} days of stock left, "
                  f"delivery takes {lead} days.", plan["shortfall"] * float(price))
        elif plan and plan["days_left"] > OVERSTOCK_DAYS:
            alert("Low", "Overstock",
                  f"{product.name}: about {plan['days_left']} days of stock, more than "
                  f"{OVERSTOCK_DAYS}. Avoid reordering.")
        for text in demand_anomalies(daily):
            alert("Medium", "Unusual demand", f"{product.name}: {text}.")

        usual = mean(daily[-28:]) if daily else 0
        adjustments = StockMovement.objects.filter(
            batch__product=product, kind=StockMovement.Kind.ADJUST,
            created_at__date__gte=today - timedelta(days=14),
        )
        for move in adjustments:
            amount = abs(float(move.quantity))
            if amount >= max(5, 2 * usual):
                alert("Medium", "Unusual adjustment",
                      f"{product.name}: {amount:g} {product.unit} removed by adjustment.")

        weeks = weekly(daily)
        if len(weeks) >= 8:
            last = sum(weeks[-4:])
            coming = sum(f[0] for f in forecast(weeks))
            change = round((coming - last) / last * 100) if last else 0
            if abs(change) >= 10:
                advice = ("consider increasing safety stock" if change > 0
                          else "consider ordering less to avoid overstock")
                insights.append(
                    f"Demand for {product.name} is projected to "
                    f"{'rise' if change > 0 else 'fall'} {abs(change)}% over the next "
                    f"4 weeks; {advice}."
                )

    overdue = PurchaseOrder.objects.filter(
        business=business, status=PurchaseOrder.Status.ORDERED, expected_date__lt=today
    ).select_related("supplier")
    for order in overdue:
        days = (today - order.expected_date).days
        alert("High", "Overdue order",
              f"Order #{order.pk} from {order.supplier.name} is {days} days overdue.")

    for supplier in Supplier.objects.filter(business=business):
        recent = supplier.orders.filter(
            status=PurchaseOrder.Status.RECEIVED,
            received_date__gte=today - timedelta(days=30),
        ).prefetch_related("items")
        bad = 0
        for order in recent:
            ordered = sum(i.quantity_ordered for i in order.items.all())
            got = sum(i.quantity_received for i in order.items.all())
            late = (order.received_date - order.expected_date).days
            bad += late >= 3 or (ordered and got / ordered < 0.8)
        if bad:
            alert("Low", "Supplier delivery",
                  f"{supplier.name}: {bad} of {len(recent)} deliveries in the last "
                  "30 days were late or short.")

    alerts.sort(key=lambda a: (ORDER[a["level"]], -a["value"]))
    return alerts, insights