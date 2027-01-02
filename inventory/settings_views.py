from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from .alert_email import configured
from .business_settings import get_settings
from .models import BusinessSettings
from .views import get_business


class SettingsForm(forms.ModelForm):
    class Meta:
        model = BusinessSettings
        fields = ["pan_vat_number", "address", "currency_symbol", "vat_rate",
                  "expiry_far_days", "expiry_mid_days", "expiry_near_days",
                  "notify_low_stock", "notify_risk", "notify_expiry", "notify_overdue",
                                    "notify_received", "notify_back_in_stock",
                  "email_alerts", "alert_email", "email_daily_summary",
                  "email_weekly_valuation", "email_orders_to_suppliers"]
        labels = {"pan_vat_number": "PAN or VAT number", "vat_rate": "VAT rate (%)",
                  "expiry_far_days": "First expiry warning (days)",
                  "expiry_mid_days": "Second expiry warning (days)",
                  "expiry_near_days": "Final expiry warning (days)"}
        help_texts = {"vat_rate": "Enter the rate that applies to your business. It starts at 0."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            is_box = isinstance(field.widget, forms.CheckboxInput)
            field.widget.attrs["class"] = "form-check-input" if is_box else "form-control"

    def clean(self):
        data = super().clean()
        far, mid, near = (data.get(k) for k in ("expiry_far_days", "expiry_mid_days", "expiry_near_days"))
        if None not in (far, mid, near) and not 1 <= near < mid < far <= 365:
            raise forms.ValidationError(
                "Warnings must run from longest to shortest, for example 60, 30 and 7 days."
            )
        wants_email = any(data.get(k) for k in
                          ("email_alerts", "email_daily_summary", "email_weekly_valuation"))
        if wants_email:
            owner_email = getattr(self.instance.business.owner, "email", "")
            if not (data.get("alert_email") or owner_email):
                self.add_error("alert_email", "Enter an email address to receive alerts, or turn email alerts off.")
        return data


@login_required
def settings_page(request):
    business = get_business(request.user)
    if not business:
        return redirect("product_list")
    form = SettingsForm(request.POST or None, instance=get_settings(business))
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Settings saved.")
        return redirect("business_settings")
    return render(request, "inventory/settings.html", {"form": form, "email_ready": configured()})
