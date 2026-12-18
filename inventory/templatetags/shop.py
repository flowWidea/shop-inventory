from django import template

from inventory.models import PurchaseOrder
from inventory.views import get_business

register = template.Library()


@register.simple_tag
def open_orders(user):
    return PurchaseOrder.objects.filter(business=get_business(user), status="ORDERED").count()