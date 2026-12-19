import re

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import timezone

from .models import MonthlyReport
from .report_ai import LANGUAGES, generate_report, month_facts
from .views import get_business


@login_required
def monthly_report(request):
    business = get_business(request.user)
    if not business:
        return redirect("product_list")
    data = request.POST if request.method == "POST" else request.GET
    month = data.get("month", "")
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", month):
        month = timezone.localdate().strftime("%Y-%m")
    language = data.get("language") if data.get("language") in LANGUAGES else "en"
    if request.method == "POST":
        report = generate_report(business, month, language)
        messages.success(request, f"Report ready. Source: {report.source}.")
        return redirect(f"{request.path}?month={month}&language={language}")
    return render(request, "inventory/monthly_report.html", {
        "month": month, "language": language, "languages": LANGUAGES,
        "facts": month_facts(business, month),
        "report": MonthlyReport.objects.filter(business=business, month=month, language=language).first(),
    })