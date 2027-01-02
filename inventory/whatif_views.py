from datetime import timedelta
from decimal import Decimal

from django import forms
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import timezone

from .forecasting import Z, daily_demand, reorder_plan
from .models import Product
from .recommend import cover_days, on_order_quantity, plan_for, stocked_products
from .views import get_business
from .choice_widgets import ProductSelect


class WhatIfForm(forms.Form):
    product = forms.ModelChoiceField(queryset=Product.objects.none(), widget=ProductSelect())
    demand_change = forms.IntegerField(
        label="Change in daily demand (%)", min_value=-90, max_value=500, initial=0)
    lead_days = forms.IntegerField(
        label="Delivery time in days (blank keeps the supplier's)", required=False,
        min_value=0, max_value=120)
    extra_stock = forms.DecimalField(
        label="Extra stock arriving now", min_value=0, initial=0, max_digits=10, decimal_places=2)
    service = forms.ChoiceField(label="Service level", choices=[(k, f"{k}%") for k in Z], initial="95")

    def __init__(self, *args, business, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["product"].queryset = Product.objects.filter(business=business)
        for field in self.fields.values():
            is_select = isinstance(field.widget, forms.Select)
            field.widget.attrs["class"] = "form-select" if is_select else "form-control"


@login_required
def whatif_page(request):
    business = get_business(request.user)
    if not business:
        return redirect("product_list")
    form = WhatIfForm(request.GET or None, business=business)
    result = None
    if request.GET and form.is_valid():
        data = form.cleaned_data
        product = next(p for p in stocked_products(business) if p.pk == data["product"].pk)
        base, _, lead = plan_for(product, data["service"])
        scaled = [d * (1 + data["demand_change"] / 100) for d in daily_demand(product)]
        lead2 = lead if data["lead_days"] is None else data["lead_days"]
        stock = float(product.stock or 0) + float(data["extra_stock"])
        scenario = reorder_plan(scaled, lead2, stock, on_order_quantity(product), data["service"],
                                cover_days(product))
        if base and scenario:
            today = timezone.localdate()
            for plan in (base, scenario):
                plan["stockout"] = today + timedelta(days=plan["days_left"])
            result = {"product": product, "base": base, "scenario": scenario,
                      "lead": lead, "lead2": lead2}
        else:
            form.add_error(None, "This product needs at least 14 days of sales history.")
    return render(request, "inventory/whatif.html", {"form": form, "result": result})