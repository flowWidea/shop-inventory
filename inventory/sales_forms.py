from decimal import Decimal

from django import forms

from .models import Product, Sale
from .choice_widgets import ProductSelect


class SaleForm(forms.Form):
    product = forms.ModelChoiceField(
        queryset=Product.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    quantity = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0.01"),
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
    )
    unit_price = forms.DecimalField(
        label="Selling price per unit (Rs)",
        max_digits=10,
        decimal_places=2,
        min_value=0,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
    )

    def __init__(self, *args, business, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["product"].queryset = Product.objects.filter(business=business)
        
        



class SaleHeaderForm(forms.Form):
    DISCOUNT_TYPES = [("amount", "Rs"), ("percent", "%")]

    payment_method = forms.ChoiceField(
        choices=Sale.Payment.choices, initial=Sale.Payment.CASH, widget=forms.RadioSelect
    )
    discount = forms.DecimalField(
        required=False, min_value=0, max_digits=12, decimal_places=2,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "placeholder": "0"}),
    )
    discount_type = forms.ChoiceField(
        required=False, choices=DISCOUNT_TYPES, initial="amount", widget=forms.RadioSelect
    )


class SaleLineForm(forms.Form):
    product = forms.ModelChoiceField(
        queryset=Product.objects.none(),
        widget=ProductSelect(group="lines"),
    )
    quantity = forms.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0.01"),
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
    )
    unit_price = forms.DecimalField(
        required=False, max_digits=10, decimal_places=2, min_value=Decimal("0.01"),
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
    )

    def __init__(self, *args, business, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["product"].queryset = Product.objects.filter(business=business)


SaleLineFormSet = forms.formset_factory(SaleLineForm, extra=5)