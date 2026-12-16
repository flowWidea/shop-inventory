from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.db import transaction

from .models import Business, phone_validator


class SignUpForm(UserCreationForm):
    shop_name = forms.CharField(max_length=120)
    phone = forms.CharField(
        max_length=10, required=False, validators=[phone_validator]
    )

    field_order = ["username", "shop_name", "phone", "password1", "password2"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    @transaction.atomic
    def save(self):
        """Create the user and their shop together, or neither."""
        user = super().save()
        Business.objects.create(
            owner=user,
            name=self.cleaned_data["shop_name"],
            phone=self.cleaned_data["phone"],
        )
        return user