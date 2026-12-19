from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import timezone

from .models import Notification
from .notifications import generate
from .views import get_business


@login_required
def notification_page(request):
    business = get_business(request.user)
    if not business:
        return redirect("product_list")
    mine = Notification.objects.filter(business=business)
    if request.method == "POST":
        action, chosen = request.POST.get("action"), request.POST.get("id", "")
        if action == "check":
            messages.success(request, f"{generate(business)} new notification(s).")
        elif action == "all":
            mine.filter(read_at=None).update(read_at=timezone.now())
        elif action == "read" and chosen.isdecimal():
            mine.filter(pk=chosen, read_at=None).update(read_at=timezone.now())
        return redirect("notifications")
    return render(request, "inventory/notifications.html",
                  {"items": mine[:100], "unread": mine.filter(read_at=None).count()})