import re

from django.conf import settings


def contact(request):
    """Makes settings.CONTACT available to every template as {{ contact }}."""
    info = dict(getattr(settings, "CONTACT", {}))
    info["phone_href"] = re.sub(r"[^\d+]", "", info.get("phone", ""))
    info["whatsapp_digits"] = re.sub(r"\D", "", info.get("whatsapp", ""))
    return {"contact": info}
