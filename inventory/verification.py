"""Email verification for new accounts. Switched on with REQUIRE_EMAIL_VERIFICATION=True in .env."""
from django.conf import settings
from django.contrib.auth.models import User
from django.core import signing
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from .alert_email import EmailError, configured, deliver, make_message, valid_email

SALT = "smartstock-verify-email"
NEUTRAL = "If an unverified account uses that address, a new link is on its way."


def make_token(user):
    return signing.dumps({"u": user.pk}, salt=SALT)


def read_token(token):
    """The user id in the link, or None if the link is forged or has expired."""
    try:
        data = signing.loads(token, salt=SALT, max_age=settings.EMAIL_VERIFICATION_MAX_AGE)
    except signing.BadSignature:  # a wrong link and an expired link both end up here
        return None
    return data.get("u") if isinstance(data, dict) else None


def send_verification_email(request, user):
    """Raise EmailError if the email cannot be sent."""
    if not configured():
        raise EmailError("Email is not set up on this server.")
    if not valid_email(user.email):
        raise EmailError("The email address is not valid.")
    link = request.build_absolute_uri(reverse("verify_email", args=[make_token(user)]))
    days = settings.EMAIL_VERIFICATION_MAX_AGE // 86400
    text = (f"Hello {user.username},\n\nPlease verify your SmartStock account by opening this link:\n\n"
            f"{link}\n\nThe link works for {days} days. If you did not sign up, ignore this email.\n")
    html = (f"<div style='font-family:Segoe UI,Arial,sans-serif;color:#0d1b4d;max-width:560px'>"
            f"<h2 style='color:#2742d8'>Verify your SmartStock account</h2>"
            f"<p>Hello {user.username}, please confirm your email address to activate your account.</p>"
            f"<p><a href='{link}' style='background:#2742d8;color:#fff;padding:10px 18px;"
            f"text-decoration:none;border-radius:6px'>Verify my account</a></p>"
            f"<p style='font-size:12px'>The link works for {days} days. If you did not sign up, ignore this email.</p></div>")
    deliver(make_message(user.email, "Action required: verify your SmartStock account", text, html))


def verify_email(request, token):
    user_id = read_token(token)
    user = User.objects.filter(pk=user_id).first() if user_id else None
    if user is None:
        return render(request, "registration/verify_message.html", {
            "title": "This link is not valid",
            "message": "The link is wrong or has expired.", "resend": True}, status=400)
    # Only an account that has never logged in may be activated this way, so an old link
    # can never switch back on an account an administrator has disabled.
    if not user.is_active and user.last_login is None:
        user.is_active = True
        user.save(update_fields=["is_active"])
    if not user.is_active:
        return render(request, "registration/verify_message.html", {
            "title": "Account not active", "message": "This account is disabled."}, status=403)
    return render(request, "registration/verify_message.html", {
        "title": "Email verified", "message": "Your account is active. You can log in now."})


@require_http_methods(["GET", "POST"])
def resend_verification(request):
    if request.method == "POST":
        address = request.POST.get("email", "").strip()
        if valid_email(address):
            for user in User.objects.filter(email__iexact=address, is_active=False, last_login__isnull=True):
                try:
                    send_verification_email(request, user)
                except EmailError:
                    pass  # the answer below is the same either way, so nothing is revealed
        return render(request, "registration/verify_message.html",
                      {"title": "Check your email", "message": NEUTRAL})
    return render(request, "registration/resend_verification.html")