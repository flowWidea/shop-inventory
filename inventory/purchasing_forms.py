from decimal import Decimal

from django import forms
from django.utils import timezone

from .models import Product, Supplier
from .choice_widgets import ProductSelect, SupplierSelect


def add_bootstrap(form):
    for field in form.fields.values():
        is_select = isinstance(field.widget, forms.Select)
        field.widget.attrs["class"] = "form-select" if is_select else "form-control"


class SupplierForm(forms.ModelForm):
    class Meta:
        model = Supplier
        fields = ["name", "phone", "email", "address", "pan_vat", "min_order_qty", "payment_terms"]

    def __init__(self, *args, business, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.business = business
        add_bootstrap(self)

    def clean_name(self):
        name = self.cleaned_data["name"]
        same_name = Supplier.objects.filter(
            business=self.instance.business, name__iexact=name
        ).exclude(pk=self.instance.pk)
        if same_name.exists():
            raise forms.ValidationError("You already have a supplier with this name.")
        return name


class PriceForm(forms.Form):
    product = forms.ModelChoiceField(
        queryset=Product.objects.none(),
        widget=ProductSelect()
    )

    price = forms.DecimalField(
        label="Price per unit (Rs)",
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0.01")
    )

    lead_time_days = forms.IntegerField(
        label="Delivery time (days)",
        min_value=0,
        required=False,
        initial=3
    )

    def __init__(self, *args, business, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["product"].queryset = Product.objects.filter(
            business=business
        )

        add_bootstrap(self)

    def clean_lead_time_days(self):
        days = self.cleaned_data["lead_time_days"]
        return 3 if days is None else days


class OrderForm(forms.Form):
    supplier = forms.ModelChoiceField(
        queryset=Supplier.objects.none(),
        widget=SupplierSelect()
    )

    def __init__(self, *args, business, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["supplier"].queryset = Supplier.objects.filter(
            business=business
        )

        add_bootstrap(self)



class OrderLineForm(forms.Form):
    product = forms.ModelChoiceField(
        queryset=Product.objects.none(),
        widget=ProductSelect(group="lines")
    )

    quantity = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0.01")
    )

    unit_cost = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0.01"),
        required=False
    )

    def __init__(self, *args, business, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["product"].queryset = Product.objects.filter(
            business=business
        )

        add_bootstrap(self)

OrderLineFormSet = forms.formset_factory(OrderLineForm, extra=5)


class ReceiveLineForm(forms.Form):
    quantity = forms.DecimalField(label="Good", max_digits=10, decimal_places=2, min_value=0)
    damaged = forms.DecimalField(
        required=False, max_digits=10, decimal_places=2, min_value=0
    )
    batch_number = forms.CharField(max_length=40, required=False)
    expiry_date = forms.DateField(
        required=False, widget=forms.DateInput(attrs={"type": "date"})
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        add_bootstrap(self)

    def clean_expiry_date(self):
        expiry = self.cleaned_data["expiry_date"]
        if expiry and expiry < timezone.localdate():
            raise forms.ValidationError("This stock has already expired.")
        return expiry