"""Role checks for every page, and the audit log."""
from contextvars import ContextVar

from django.core.exceptions import PermissionDenied
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import (AuditEntry, Membership, Product, PurchaseOrder, StockMovement,
                     Supplier, SupplierProduct,Sale,GoodsReceipt)
from .views import get_business

STAFF_PAGES = {
    "product_list",
    "receive_stock",
    "record_sale",
    "sales_list",
    "sale_new",
    "sale_receipt",
    "sale_receipt_pdf",
    "expiry_list",
    "login",
    "logout",
    "signup",
    "about",
    "food_management",
}
ADMIN_ONLY = {"team", "audit_log", "business_settings"}
actor = ContextVar("actor", default=None)

DESCRIBE = {
    Product: lambda p: f"product {p.name}",
    Supplier: lambda s: f"supplier {s.name}",
    SupplierProduct: lambda o: f"price of {o.product.name} from {o.supplier.name}",
    PurchaseOrder: lambda o: f"order #{o.pk} ({o.get_status_display()})",
    Sale: lambda s: f"sale {s.number} ({s.get_status_display()}, total {s.total})",
    StockMovement: lambda m: f"stock movement: {m.get_kind_display()} "
                             f"{abs(m.quantity)} of {m.batch.product.name}",
    Membership: lambda m: f"team member {m.user.username} "
                          f"({m.get_role_display()}, "
                          f"{'active' if m.user.is_active else 'disabled'})",
    GoodsReceipt: lambda r: f"delivery for order #{r.order_id}",
}


def role_of(user):
    membership = Membership.objects.filter(user=user).first()
    return membership.get_role_display() if membership else "Admin"


@receiver(post_save)
def record(sender, instance, created, **kwargs):
    who = actor.get()
    if who and sender in DESCRIBE:
        verb = "Added" if created else "Updated"
        AuditEntry.objects.create(
            user=who[0], business=who[1],
            action=f"{verb} {DESCRIBE[sender](instance)}"[:200],
        )


class RoleMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = actor.set(None)
        try:
            return self.get_response(request)
        finally:
            actor.reset(token)

    def process_view(self, request, view_func, view_args, view_kwargs):
        match = request.resolver_match
        if not request.user.is_authenticated or match.namespace == "admin":
            return None
        request.role = role_of(request.user)
        business = get_business(request.user)
        if business:
            actor.set((request.user, business))
        if request.role == "Staff" and match.url_name not in STAFF_PAGES:
            raise PermissionDenied
        if request.role == "Manager" and match.url_name in ADMIN_ONLY:
            raise PermissionDenied
        return None