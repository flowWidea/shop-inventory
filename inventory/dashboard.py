from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.db.models import DecimalField, F, Q, Sum
from django.db.models.functions import TruncDate
from django.shortcuts import redirect, render
from django.utils import timezone

from .models import Product, SalesRecord, StockBatch, StockMovement, Supplier
from .reliability import supplier_score
from .views import EXPIRY_WARNING_DAYS, get_business

MONEY = DecimalField(max_digits=14, decimal_places=2)


@login_required
def dashboard(request):
    business = get_business(request.user)
    if not business:
        return redirect("product_list")

    today = timezone.localdate()
    days = [today - timedelta(days=n) for n in range(29, -1, -1)]
    sales = SalesRecord.objects.filter(
        product__business=business, sold_at__date__gte=days[0]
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
        expiry_date__range=(today, today + timedelta(days=EXPIRY_WARNING_DAYS)),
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

    charts = {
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
            "low_stock": low_stock,
            "expiring": expiring,
            "loss": -loss,
            "business": business,
            "stock_value": stock_value,
            "product_count": len(products),
        },
    )