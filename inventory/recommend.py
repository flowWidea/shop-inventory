"""Explainable supplier ranking and purchase order suggestions."""
from django.db.models import F, Q, Sum
from django.utils import timezone

from .forecasting import daily_demand, reorder_plan
from .models import Product, PurchaseOrder, PurchaseOrderItem
from .reliability import supplier_score

WEIGHTS = {"price": 30, "on_time": 25, "fill": 15, "quality": 15, "lead": 15}
NO_HISTORY = 0.5  # neutral mark for a supplier with no delivery record


def rank_suppliers(product):
    """Best first. Each part is scored from 0 to 1, then weighted to 100."""
    offers = list(product.supplier_prices.select_related("supplier").order_by("pk"))
    if not offers:
        return []
    low_price = min(o.price for o in offers)
    low_lead = min(o.lead_time_days for o in offers)
    ranked = []
    for offer in offers:
        record = supplier_score(offer.supplier)
        parts = {
            "price": float(low_price / offer.price) if offer.price else 1,
            "on_time": record["on_time"] / 100 if record else NO_HISTORY,
            "quality": record["quality"] / 100 if record else NO_HISTORY,
            "lead": (low_lead + 1) / (offer.lead_time_days + 1),
        }
        score = round(sum(WEIGHTS[k] * v for k, v in parts.items()))
        ranked.append({"offer": offer, "score": score, "record": record})
    return sorted(ranked, key=lambda r: (-r["score"], r["offer"].price))


def stocked_products(business):
    sellable = Q(batches__expiry_date__isnull=True) | Q(
        batches__expiry_date__gte=timezone.localdate()
    )
    return (
        Product.objects.filter(business=business)
        .annotate(stock=Sum("batches__quantity", filter=sellable))
        .order_by("name")
    )


def on_order_quantity(product):
    """Units still to arrive on open orders."""
    total = PurchaseOrderItem.objects.filter(
        product=product, order__status=PurchaseOrder.Status.ORDERED
    ).aggregate(n=Sum(F("quantity_ordered") - F("quantity_received")))["n"]
    return float(total or 0)

def cover_days(product):
    """Days of sales an order should cover. Short-life food is never ordered beyond its shelf life."""
    return min(14, product.shelf_life_days) if product.shelf_life_days else 14

def plan_for(product, service="95"):
    """Reorder plan using the recommended supplier's delivery time."""
    ranked = rank_suppliers(product)
    lead = ranked[0]["offer"].lead_time_days if ranked else 3

    plan = reorder_plan(
        daily_demand(product),
        lead,
        float(product.stock or 0),
        on_order_quantity(product),
        service,
        cover_days(product),
    )

    return plan, ranked, lead


def suggestions(business):
    """Group products that need ordering by their recommended supplier."""
    groups, unpriced = {}, []
    for product in stocked_products(business):
        plan, ranked, _ = plan_for(product)
        if not plan or not plan["order"]:
            continue
        if not ranked:
            unpriced.append(product)
            continue
        best = ranked[0]
        supplier = best["offer"].supplier
        group = groups.setdefault(
            supplier.pk, {"supplier": supplier, "lines": [], "total": 0}
        )
        cost = plan["order"] * best["offer"].price
        group["lines"].append(
            {"product": product, "plan": plan, "best": best, "others": ranked[1:], "cost": cost}
        )
        group["total"] += cost
    return groups, unpriced