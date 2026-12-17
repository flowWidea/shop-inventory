from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from .insights import build_report
from .views import get_business


@login_required
def alerts_page(request):
    business = get_business(request.user)
    if not business:
        return redirect("product_list")
    alerts, insights = build_report(business)
    return render(request, "inventory/alerts.html",
                  {"alerts": alerts, "insights": insights})