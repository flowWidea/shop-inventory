from decimal import Decimal

from django import forms
from django.utils import timezone
from .models import StockBatch, StockMovement
from .models import Product, Supplier
from .choice_widgets import BatchSelect, ProductSelect, SupplierSelect   


class ReceiveStockForm(forms.Form):
    product = forms.ModelChoiceField(queryset=Product.objects.none(), widget=ProductSelect())
    supplier = forms.ModelChoiceField(
        queryset=Supplier.objects.none(), required=False, widget=SupplierSelect()
    )
    quantity = forms.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0.01")
    )
    unit_cost = forms.DecimalField(
        label="Cost per unit (Rs)", max_digits=10, decimal_places=2, min_value=0
    )
    expiry_date = forms.DateField(
        required=False, widget=forms.DateInput(attrs={"type": "date"})
    )
    batch_number = forms.CharField(max_length=40, required=False)
    manufactured_on = forms.DateField(
        required=False, widget=forms.DateInput(attrs={"type": "date"})
    )

    def __init__(self, *args, business, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["product"].queryset = Product.objects.filter(business=business)
        self.fields["supplier"].queryset = Supplier.objects.filter(business=business)
        for field in self.fields.values():
            is_select = isinstance(field.widget, forms.Select)
            field.widget.attrs["class"] = "form-select" if is_select else "form-control"
    
    
    def clean(self):
        data = super().clean()
        made, expiry = data.get("manufactured_on"), data.get("expiry_date")
        if made and made > timezone.localdate():
            self.add_error("manufactured_on", "The manufacture date is in the future.")
        elif made and expiry and made > expiry:
            self.add_error("manufactured_on", "It must be before the expiry date.")
        return data
    
    
    def clean_expiry_date(self):
        expiry = self.cleaned_data["expiry_date"]
        if expiry and expiry < timezone.localdate():
            raise forms.ValidationError("This stock has already expired.")
        return expiry
    
    
class BatchChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, batch):
        expiry = batch.expiry_date or "no expiry"
        return f"{batch.product.name}: {batch.quantity} left, expiry {expiry}"


class WriteOffForm(forms.Form):
    batch = BatchChoiceField(queryset=StockBatch.objects.none(), widget=BatchSelect())
    quantity = forms.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0.01")
    )
    kind = forms.ChoiceField(
        label="Reason",
        choices=[
            (StockMovement.Kind.EXPIRED, "Expired"),
            (StockMovement.Kind.ADJUST, "Spoiled, damaged, missing or miscounted"),
        ],
    )
    note = forms.CharField(max_length=200, required=False)

    def __init__(self, *args, business, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["batch"].queryset = (
            StockBatch.objects.filter(product__business=business, quantity__gt=0)
            .select_related("product")
            .order_by("product__name", "expiry_date")
        )
        for field in self.fields.values():
            is_select = isinstance(field.widget, forms.Select)
            field.widget.attrs["class"] = "form-select" if is_select else "form-control"