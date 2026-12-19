from django import template

from inventory.models import Notification, PurchaseOrder
from inventory.views import get_business

register = template.Library()


@register.simple_tag
def open_orders(user):
    return PurchaseOrder.objects.filter(business=get_business(user), status="ORDERED").count()




@register.simple_tag
def unread_count(user):
    return Notification.objects.filter(business=get_business(user), read_at=None).count()