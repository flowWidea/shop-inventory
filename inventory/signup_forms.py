from django import forms
from django.conf import settings
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.db import transaction

from .models import Business, phone_validator


class SignUpForm(UserCreationForm):
    shop_name = forms.CharField(max_length=120)
    phone = forms.CharField(
        max_length=10, required=False, validators=[phone_validator]
    )
    email = forms.EmailField(required=False)

    field_order = ["username", "shop_name", "phone", "email", "password1", "password2"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # With email verification on, the address is needed to send the verification link.
        self.fields["email"].required = settings.REQUIRE_EMAIL_VERIFICATION
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def clean_email(self):
        email = self.cleaned_data["email"].strip()
        if (settings.REQUIRE_EMAIL_VERIFICATION and email
                and User.objects.filter(email__iexact=email).exists()):
            raise forms.ValidationError("An account with this email address already exists.")
        return email

    @transaction.atomic
    def save(self):
        """Create the user and their shop together, or neither."""
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        # With verification on, the account stays switched off until the link is opened.
        user.is_active = not settings.REQUIRE_EMAIL_VERIFICATION
        user.save()
        Business.objects.create(
            owner=user,
            name=self.cleaned_data["shop_name"],
            phone=self.cleaned_data["phone"],
        )
        return user