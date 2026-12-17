from django import forms

from .models import Product


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ["name", "sku", "category", "unit", "reorder_level"]
        labels = {"sku": "SKU"}

    def __init__(self, *args, business, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.business = business
        for field in self.fields.values():
            is_select = isinstance(field.widget, forms.Select)
            field.widget.attrs["class"] = "form-select" if is_select else "form-control"
        # Changing kg to pieces would corrupt the meaning of existing stock.
        if self.instance.pk and self.instance.batches.exists():
            self.fields["unit"].disabled = True

    def clean_name(self):
        name = self.cleaned_data["name"]
        same_name = Product.objects.filter(
            business=self.instance.business, name__iexact=name
        ).exclude(pk=self.instance.pk)
        if same_name.exists():
            raise forms.ValidationError("You already have a product with this name.")
        return name

    def clean_sku(self):
        sku = self.cleaned_data["sku"].strip().upper()
        same_sku = Product.objects.filter(
            business=self.instance.business, sku__iexact=sku
        ).exclude(pk=self.instance.pk)
        if sku and same_sku.exists():
            raise forms.ValidationError("Another product already uses this SKU.")
        return sku