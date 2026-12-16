from django.contrib import messages
from django.contrib.auth import login
from django.shortcuts import redirect, render

from .signup_forms import SignUpForm


def signup(request):
    if request.user.is_authenticated:
        return redirect("product_list")

    form = SignUpForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, "Your account and shop are ready.")
        return redirect("product_list")
    return render(request, "registration/signup.html", {"form": form})