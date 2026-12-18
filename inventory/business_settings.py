from .models import BusinessSettings


def get_settings(business):
    """The shop's settings, created with defaults the first time they are needed."""
    return BusinessSettings.objects.get_or_create(business=business)[0]