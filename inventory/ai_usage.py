"""A daily cap on AI requests per shop, so a free key is not used up by one user."""
from django.conf import settings
from django.utils import timezone

from .models import AiCall


def allowed(business):
    today = AiCall.objects.filter(business=business, created_at__date=timezone.localdate())
    return today.count() < settings.AI_DAILY_LIMIT


def record(business):
    AiCall.objects.create(business=business)