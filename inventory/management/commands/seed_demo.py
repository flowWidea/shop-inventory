"""Create a demo shop with 12 weeks of SIMULATED sales."""
import random
import secrets
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from inventory.models import Business, Product, StockMovement, Supplier, SupplierProduct
from inventory.services import receive_stock, record_sale

# name, unit, base daily sales, daily trend, final stock, price
ITEMS = [("Rice", "kg", 8, 0.08, 40, 110), ("Cooking oil", "l", 5, 0, 60, 260),
         ("Noodles", "pkt", 12, -0.06, 200, 25), ("Soap", "pcs", 2, 0, 90, 45)]


class Command(BaseCommand):
    help = "Create demo data (simulated)."

    @transaction.atomic
    def handle(self, *args, **options):
        if User.objects.filter(username="demo").exists():
            raise CommandError("The demo user already exists.")
        random.seed(42)
        password = secrets.token_urlsafe(9)
        user = User.objects.create_user("demo", password=password)
        shop = Business.objects.create(owner=user, name="Demo Kirana (simulated data)")
        supplier = Supplier.objects.create(business=shop, name="Demo Traders")
        now = timezone.now()
        for name, unit, base, trend, stock, price in ITEMS:
            product = Product.objects.create(business=shop, name=name, unit=unit, reorder_level=20)
            SupplierProduct.objects.create(supplier=supplier, product=product, price=price * 0.8, lead_time_days=4)
            sales = [max(1, round(base + trend * day + random.uniform(-2, 2))) for day in range(84)]
            batch = receive_stock(product, sum(sales) + stock, price * 0.8, supplier)
            StockMovement.objects.filter(batch=batch).update(created_at=now - timedelta(days=85))
            for day, quantity in enumerate(sales):
                when = now - timedelta(days=84 - day)
                sale = record_sale(product, quantity, price)
                type(sale).objects.filter(pk=sale.pk).update(sold_at=when)
                sale.movements.update(created_at=when)
        self.stdout.write(f"Log in as demo with password {password}")