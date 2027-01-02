from django import forms


class SearchSelect(forms.Select):
    """A normal <select> that combobox.js turns into a type-to-filter box.

    Without JavaScript it still works as a plain dropdown, and the server checks
    the chosen value exactly as before. Options can carry extra search text
    (data-code) and numbers (data-qty) for the page scripts."""

    def __init__(self, attrs=None, placeholder="Search...", group=None):
        base = {"class": "form-select", "data-combobox": "1", "data-placeholder": placeholder}
        if group:
            base["data-unique-group"] = group  # the same item may be picked only once in this group
        base.update(attrs or {})
        super().__init__(base)

    def extra_attrs(self, instance):
        return {}

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        instance = getattr(value, "instance", None)
        if instance is not None:
            for key, val in self.extra_attrs(instance).items():
                if val not in ("", None):
                    option["attrs"][key] = val
        return option


class ProductSelect(SearchSelect):
    def __init__(self, attrs=None, placeholder="Search product or code...", group=None):
        super().__init__(attrs, placeholder, group)

    def extra_attrs(self, product):
        return {"data-code": product.sku or ""}


class SupplierSelect(SearchSelect):
    def __init__(self, attrs=None, placeholder="Search supplier...", group=None):
        super().__init__(attrs, placeholder, group)


class BatchSelect(SearchSelect):
    def __init__(self, attrs=None, placeholder="Search item or batch...", group=None):
        super().__init__(attrs, placeholder, group)

    def extra_attrs(self, batch):
        return {"data-code": batch.batch_number or "", "data-qty": str(batch.quantity)}