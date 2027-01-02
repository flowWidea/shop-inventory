from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.db import transaction
from django.shortcuts import redirect, render

from .alert_email import EmailError
from .signup_forms import SignUpForm
from .verification import send_verification_email


def signup(request):
    if request.user.is_authenticated:
        return redirect("product_list")

    form = SignUpForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if not settings.REQUIRE_EMAIL_VERIFICATION:
            user = form.save()
            login(request, user)
            messages.success(request, "Your account and shop are ready.")
            return redirect("product_list")
        try:
            with transaction.atomic():  # if the email cannot be sent, nothing is created
                user = form.save()
                send_verification_email(request, user)
        except EmailError:
            form.add_error(None, "We could not send the verification email. "
                                 "Check the address and try again.")
        else:
            messages.success(request, f"We sent a verification link to {user.email}. "
                                      "Open it to activate your account, then log in.")
            return redirect("login")
    return render(request, "registration/signup.html", {"form": form})