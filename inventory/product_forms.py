import uuid
from decimal import Decimal
from io import BytesIO

from django import forms
from django.core.files.base import ContentFile
from PIL import Image, UnidentifiedImageError

from .models import Product


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ["name", "sku", "category", "unit", "reorder_level",
                  "purchase_price", "selling_price", "image", "purchase_price", "selling_price", "shelf_life_days", "image"]
        labels = {"sku": "SKU", "image": "Photo"}

    def __init__(self, *args, business, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.business = business
        for name in ("purchase_price", "selling_price"):
            self.fields[name].required = False
        for field in self.fields.values():
            is_select = isinstance(field.widget, forms.Select)
            field.widget.attrs["class"] = "form-select" if is_select else "form-control"
        # Changing kg to pieces would corrupt the meaning of existing stock.
        if self.instance.pk and self.instance.batches.exists():
            self.fields["unit"].disabled = True

    def clean_image(self):
        """Accept JPEG, PNG or WebP up to 5 MB. Store a small JPEG (max 600 px)."""
        upload = self.cleaned_data.get("image")
        if not upload or not hasattr(upload, "content_type"):
            return upload  # nothing new was uploaded, or the photo is being cleared
        if upload.size > 5 * 1024 * 1024:
            raise forms.ValidationError("The photo must be smaller than 5 MB.")
        try:
            picture = Image.open(upload)
            if picture.format not in ("JPEG", "PNG", "WEBP"):
                raise forms.ValidationError("Use a JPEG, PNG or WebP photo.")
            picture = picture.convert("RGBA")
        except (UnidentifiedImageError, OSError):
            raise forms.ValidationError("This file is not a readable photo.")
        picture.thumbnail((600, 600))
        flat = Image.new("RGB", picture.size, "white")
        flat.paste(picture, mask=picture.getchannel("A"))
        out = BytesIO()
        flat.save(out, "JPEG", quality=85)
        return ContentFile(out.getvalue(), name=f"{uuid.uuid4().hex}.jpg")

    def save(self, commit=True):
        old = Product.objects.get(pk=self.instance.pk).image if self.instance.pk else None
        product = super().save(commit)
        if old and old.name != product.image.name:
            old.delete(save=False)  # do not keep replaced photos
        return product

    def clean_purchase_price(self):
        return self.cleaned_data["purchase_price"] or Decimal("0")

    def clean_selling_price(self):
        return self.cleaned_data["selling_price"] or Decimal("0")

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