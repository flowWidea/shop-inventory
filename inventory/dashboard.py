from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.db.models import DecimalField, F, Q, Sum
from django.db.models.functions import TruncDate
from django.shortcuts import redirect, render
from django.utils import timezone

from .models import Product, SalesRecord, StockBatch, StockMovement, Supplier
from .reliability import supplier_score
from .business_settings import get_settings
from .finance import sales_profit
from .views import get_business

MONEY = DecimalField(max_digits=14, decimal_places=2)


@login_required
def dashboard(request):
    business = get_business(request.user)
    if not business:
        return redirect("product_list")

    today = timezone.localdate()
    span = int(request.GET.get("range", 30)) if request.GET.get("range") in ("7", "30", "90") else 30
    days = [today - timedelta(days=n) for n in range(span - 1, -1, -1)]
    sales = SalesRecord.objects.filter(
        product__business=business, sold_at__date__gte=days[0], cancelled=False
    )
    revenue = Sum(F("quantity") * F("unit_price"), output_field=MONEY)

    daily = dict(
        sales.annotate(day=TruncDate("sold_at"))
        .values("day")
        .annotate(revenue=revenue)
        .order_by("day")
        .values_list("day", "revenue")
    )
    top = (
        sales.values("product_id", "product__name")
        .annotate(revenue=revenue)
        .order_by("-revenue")[:5]
    )

    sellable = Q(batches__expiry_date__isnull=True) | Q(
        batches__expiry_date__gte=today
    )
    products = Product.objects.filter(business=business).annotate(
        stock=Sum("batches__quantity", filter=sellable)
    )
    low_stock = sum((p.stock or 0) <= p.reorder_level for p in products)

    expiring = StockBatch.objects.filter(
        product__business=business,
        quantity__gt=0,
        expiry_date__range=(today, today + timedelta(days=get_settings(business).expiry_mid_days),
        ),
    ).count()

    loss = StockMovement.objects.filter(
        batch__product__business=business,
        kind__in=[StockMovement.Kind.EXPIRED, StockMovement.Kind.ADJUST],
        created_at__date__gte=today.replace(day=1),
    ).aggregate(
        total=Sum(F("quantity") * F("batch__unit_cost"), output_field=MONEY)
    )["total"] or Decimal("0")

    stock_value = StockBatch.objects.filter(
        Q(expiry_date__isnull=True) | Q(expiry_date__gte=today),
        product__business=business,
    ).aggregate(
        total=Sum(F("quantity") * F("unit_cost"), output_field=MONEY)
    )["total"] or Decimal("0")

    scores = [
        (s.name, supplier_score(s))
        for s in Supplier.objects.filter(business=business)
    ]
    scores = [(name, score["score"]) for name, score in scores if score]

    units = sum((p.stock or 0) for p in products)
    sold = dict(sales.values_list("product_id").annotate(n=Sum("quantity")).order_by())
    low_items, insights = [], []
    for p in products:
        stock = p.stock or Decimal("0")
        if stock <= p.reorder_level:
            low_items.append((p, stock))
        daily_use = sold.get(p.pk, Decimal("0")) / span
        if daily_use and stock / daily_use <= 7:
            need = max(daily_use * 14 - stock, Decimal("0"))
            insights.append((p, int(stock / daily_use), round(need, 1)))
        elif stock and not daily_use:
            insights.append((p, None, stock))

    movements = StockMovement.objects.filter(batch__product__business=business)
    flow = {}
    for kind in (StockMovement.Kind.IN, StockMovement.Kind.SALE):
        rows = dict(
            movements.filter(kind=kind, created_at__date__gte=days[0])
            .annotate(day=TruncDate("created_at"))
            .values("day").annotate(n=Sum("quantity")).order_by()
            .values_list("day", "n")
        )
        flow[kind] = [abs(float(rows.get(day, 0))) for day in days]
    mix = sorted(
        ((p.name, float(p.stock or 0)) for p in products), key=lambda r: -r[1]
    )[:6]

    profit = sales_profit(business, days[0], today + timedelta(days=1))
    by_category = (
        StockBatch.objects.filter(
            Q(expiry_date__isnull=True) | Q(expiry_date__gte=today),
            product__business=business
        )
        .values("product__category")
        .annotate(value=Sum(F("quantity") * F("unit_cost"), output_field=MONEY))
        .order_by("-value")
    )

    charts = {
        "category": {
            "labels": [r["product__category"] or "Uncategorised" for r in by_category],
            "values": [float(r["value"]) for r in by_category],
        },
        "flow": {"labels": [d.strftime("%b %d") for d in days],
                 "in": flow["IN"], "out": flow["SALE"]},
        "mix": {"labels": [n for n, _ in mix], "values": [v for _, v in mix]},
        "sales": {
            "labels": [day.strftime("%b %d") for day in days],
            "values": [float(daily.get(day, 0)) for day in days],
        },
        "top": {
            "labels": [row["product__name"] for row in top],
            "values": [float(row["revenue"]) for row in top],
        },
        "suppliers": {
            "labels": [name for name, _ in scores],
            "values": [score for _, score in scores],
        },
    }
    return render(
        request,
        "inventory/dashboard.html",
        {
            "charts": charts,
            "span": span,
            "profit": profit,
            "units": units,
            "supplier_count": Supplier.objects.filter(business=business).count(),
            "recent": movements.select_related("batch__product").order_by("-created_at")[:6],
            "low_items": low_items[:6],
            "insights": insights[:6],
            "low_stock": low_stock,
            "expiring": expiring,
            "loss": -loss,
            "business": business,
            "stock_value": stock_value,
            "product_count": len(products),
        },
    )