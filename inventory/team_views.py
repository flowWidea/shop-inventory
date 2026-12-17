from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render

from .models import AuditEntry, Membership
from .views import get_business


class MemberForm(UserCreationForm):
    role = forms.ChoiceField(choices=Membership.Role.choices)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            field.widget.attrs["class"] = "form-select" if name == "role" else "form-control"


@login_required
def team(request):
    business = get_business(request.user)
    if not business:
        return redirect("product_list")
    form = MemberForm(request.POST or None)
    if request.method == "POST":
        if "member" in request.POST:
            chosen = request.POST["member"]
            member = get_object_or_404(
                Membership, business=business,
                pk=chosen if chosen.isdecimal() else 0,
            )
            with transaction.atomic():
                member.user.is_active = not member.user.is_active
                member.user.save(update_fields=["is_active"])
                member.save()  # writes the audit entry
            messages.success(request, f"Updated {member.user.username}.")
            return redirect("team")
        if form.is_valid():
            with transaction.atomic():
                user = form.save()
                Membership.objects.create(
                    user=user, business=business, role=form.cleaned_data["role"]
                )
            messages.success(request, f"Added {user.username}.")
            return redirect("team")
    members = business.members.select_related("user").order_by("user__username")
    return render(request, "inventory/team.html", {"members": members, "form": form})


@login_required
def audit_log(request):
    business = get_business(request.user)
    if not business:
        return redirect("product_list")
    entries = AuditEntry.objects.filter(business=business).select_related("user")[:100]
    return render(request, "inventory/audit_log.html", {"entries": entries})