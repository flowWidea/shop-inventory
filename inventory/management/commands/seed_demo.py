"""Create a demo shop with 12 weeks of SIMULATED sales."""
import random
import secrets
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from inventory.models import (Business, Product, PurchaseOrder, PurchaseOrderItem,
                              StockMovement, Supplier, SupplierProduct)
from inventory.services import receive_stock, record_sale

# name, unit, base daily sales, daily trend, final stock, price
ITEMS = [("Rice", "kg", 8, 0.08, 40, 110), ("Cooking oil", "l", 5, 0, 60, 260),
         ("Noodles", "pkt", 12, -0.06, 200, 25), ("Soap", "pcs", 2, 0, 90, 45)]


class Command(BaseCommand):
    help = "Create demo data (simulated)."

    def add_arguments(self, parser):
        parser.add_argument("--username", default="demo")

    @transaction.atomic
    def handle(self, *args, **options):
        username = options["username"]
        if User.objects.filter(username=username).exists():
            raise CommandError(f"User {username} already exists. Try --username demo2")
        random.seed(42)
        password = secrets.token_urlsafe(9)
        user = User.objects.create_user(username, password=password)
        shop = Business.objects.create(owner=user, name="Demo Kirana (simulated data)")
        # name, price factor, delivery days, days late on 5 past orders, share delivered
        suppliers = []
        for name, factor, lead, late, share in [
            ("Budget Traders", 0.75, 6, 3, 0.7),
            ("Reliable Suppliers", 0.8, 4, 0, 1),
            ("Express Wholesale", 1.1, 2, 0, 1),
        ]:
            supplier = Supplier.objects.create(business=shop, name=name)
            suppliers.append((supplier, factor, lead, late, share))
        supplier = suppliers[1][0]
        now = timezone.now()
        for name, unit, base, trend, stock, price in ITEMS:
            product = Product.objects.create(business=shop, name=name, unit=unit, reorder_level=20)
            for other, factor, lead, _, _ in suppliers:
                SupplierProduct.objects.create(supplier=other, product=product, price=round(price * factor, 2), lead_time_days=lead)
            sales = [max(1, round(base + trend * day + random.uniform(-2, 2))) for day in range(84)
                     ]
            if name == "Soap":
                sales[-1] = 18  # simulated demand spike yesterday
            batch = receive_stock(product, sum(sales) + stock, price * 0.8, supplier)
            StockMovement.objects.filter(batch=batch).update(created_at=now - timedelta(days=85))
            for day, quantity in enumerate(sales):
                when = now - timedelta(days=84 - day)
                sale = record_sale(product, quantity, price)
                type(sale).objects.filter(pk=sale.pk).update(sold_at=when)
                sale.movements.update(created_at=when)
        first = Product.objects.filter(business=shop).first()
        for other, _, _, late, share in suppliers:
            for number in range(5):
                expected = timezone.localdate() - timedelta(days=10 * (number + 1))
                order = PurchaseOrder.objects.create(
                    business=shop, supplier=other, status="RECEIVED",
                    ordered_at=now - timedelta(days=10 * (number + 1) + 5),
                    expected_date=expected, received_date=expected + timedelta(days=late),
                )
                PurchaseOrderItem.objects.create(order=order, product=first, quantity_ordered=100,
                                                 quantity_received=100 * share, unit_cost=80)
        soap = Product.objects.get(business=shop, name="Soap")
        overdue = PurchaseOrder.objects.create(
            business=shop, supplier=suppliers[0][0],
            expected_date=timezone.localdate() - timedelta(days=2),
        )
        PurchaseOrderItem.objects.create(order=overdue, product=soap, quantity_ordered=50, unit_cost=33)
        self.stdout.write(f"Log in as {username} with password {password}")