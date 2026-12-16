from decimal import Decimal

from django import forms
from django.utils import timezone

from .models import Product, Supplier


class ReceiveStockForm(forms.Form):
    product = forms.ModelChoiceField(queryset=Product.objects.none())
    supplier = forms.ModelChoiceField(queryset=Supplier.objects.none(), required=False)
    quantity = forms.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0.01")
    )
    unit_cost = forms.DecimalField(
        label="Cost per unit (Rs)", max_digits=10, decimal_places=2, min_value=0
    )
    expiry_date = forms.DateField(
        required=False, widget=forms.DateInput(attrs={"type": "date"})
    )

    def __init__(self, *args, business, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["product"].queryset = Product.objects.filter(business=business)
        self.fields["supplier"].queryset = Supplier.objects.filter(business=business)
        for field in self.fields.values():
            is_select = isinstance(field.widget, forms.Select)
            field.widget.attrs["class"] = "form-select" if is_select else "form-control"

    def clean_expiry_date(self):
        expiry = self.cleaned_data["expiry_date"]
        if expiry and expiry < timezone.localdate():
            raise forms.ValidationError("This stock has already expired.")
        return expiry