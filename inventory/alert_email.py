"""Email alerts. Sends one email through the SMTP account configured in .env."""
import logging
import smtplib

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.mail import BadHeaderError, EmailMultiAlternatives
from django.core.validators import validate_email
from django.utils.html import escape

log = logging.getLogger(__name__)


class EmailError(Exception):
    pass


def configured():
    """True when the server can send. The SMTP backend needs a login; the console,
    file and test backends (used in development and tests) need nothing."""
    if settings.EMAIL_BACKEND.endswith("smtp.EmailBackend"):
        return bool(settings.EMAIL_HOST and settings.EMAIL_HOST_USER and settings.EMAIL_HOST_PASSWORD)
    return True


def valid_email(address):
    try:
        validate_email(address or "")
    except ValidationError:
        return False
    return True


def recipient(business, config):
    """The address set under Settings, else the owner account's email, else ''."""
    return (config.alert_email or getattr(business.owner, "email", "") or "").strip()


def build_message(to, shop_name, messages):
    shop = " ".join(shop_name.split())  # one line only: a newline in a subject is rejected
    count = len(messages)
    subject = f"SmartStock: {count} new alert{'s' if count != 1 else ''} for {shop}"
    footer = ("You get this email because email alerts are turned on under Settings in SmartStock. "
              "Turn them off there at any time.")
    text = (f"SmartStock has {count} new alert{'s' if count != 1 else ''} for {shop}:\n\n"
            + "\n".join(f"- {m}" for m in messages)
            + f"\n\nOpen SmartStock to see the details and mark them as read.\n\n{footer}\n")
    items = "".join(f"<li style='margin:0 0 6px'>{escape(m)}</li>" for m in messages)
    html = (f"<div style='font-family:Segoe UI,Arial,sans-serif;color:#0d1b4d;max-width:560px'>"
            f"<h2 style='margin:0 0 4px;color:#2742d8'>SmartStock</h2>"
            f"<p style='margin:0 0 14px'>{count} new alert{'s' if count != 1 else ''} for <b>{escape(shop)}</b></p>"
            f"<ul style='padding-left:18px;margin:0 0 16px'>{items}</ul>"
            f"<p style='margin:0 0 14px'>Open SmartStock to see the details and mark them as read.</p>"
            f"<p style='font-size:12px;color:#4d5a8a;margin:0'>{escape(footer)}</p></div>")
    message = EmailMultiAlternatives(subject, text, settings.DEFAULT_FROM_EMAIL, [to])
    message.attach_alternative(html, "text/html")
    return message


def send_alert_email(to, shop_name, messages):
    """Raise EmailError unless the mail server accepts the email."""
    if not valid_email(to):
        raise EmailError("The alert email address is not valid.")
    try:
        sent = build_message(to, shop_name, messages).send(fail_silently=False)
    except (smtplib.SMTPException, OSError, BadHeaderError) as problem:
        log.warning("Alert email to %s failed: %s", to, problem)  # server reply only, never the password
        raise EmailError(f"The email could not be sent ({type(problem).__name__}).")
    if not sent:
        raise EmailError("The mail server did not accept the email.")