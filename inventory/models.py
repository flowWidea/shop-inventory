from django.conf import settings
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.utils import timezone

phone_validator = RegexValidator(r"^\d{10}$", "Enter a 10-digit phone number.")


class Business(models.Model):
    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="business"
    )
    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=10, blank=True, validators=[phone_validator])

    class Meta:
        verbose_name_plural = "businesses"

    def __str__(self):
        return self.name


class Supplier(models.Model):
    business = models.ForeignKey(
        Business, on_delete=models.CASCADE, related_name="suppliers"
    )
    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=10, blank=True, validators=[phone_validator])

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["business", "name"], name="unique_supplier_per_business"
            )
        ]

    def __str__(self):
        return self.name


class Product(models.Model):
    class Unit(models.TextChoices):
        PIECE = "pcs", "Piece"
        KILOGRAM = "kg", "Kilogram"
        LITRE = "l", "Litre"
        PACKET = "pkt", "Packet"

    business = models.ForeignKey(
        Business, on_delete=models.CASCADE, related_name="products"
    )
    name = models.CharField(max_length=120)
    sku = models.CharField(max_length=40, blank=True)
    category = models.CharField(max_length=60, blank=True)
    unit = models.CharField(max_length=3, choices=Unit.choices, default=Unit.PIECE)
    reorder_level = models.DecimalField(
        max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["business", "name"], name="unique_product_per_business"
            ),
            models.UniqueConstraint(
                fields=["business", "sku"],
                condition=~models.Q(sku=""),
                name="unique_sku_per_business",
            ),
        ]

    def __str__(self):
        return self.name


class StockBatch(models.Model):
    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name="batches"
    )
    supplier = models.ForeignKey(
        Supplier, on_delete=models.SET_NULL, null=True, blank=True
    )
    quantity = models.DecimalField(max_digits=10, decimal_places=2)
    unit_cost = models.DecimalField(max_digits=10, decimal_places=2)
    expiry_date = models.DateField(null=True, blank=True)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "stock batches"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gte=0), name="batch_quantity_not_negative"
            )
        ]

    def __str__(self):
        return f"{self.product} ({self.quantity})"


class SalesRecord(models.Model):
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="sales")
    quantity = models.DecimalField(max_digits=10, decimal_places=2)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    sold_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-sold_at", "-pk"]

    def __str__(self):
        return f"{self.product.name} x {self.quantity}"

    @property
    def total(self):
        return self.quantity * self.unit_price


class StockMovement(models.Model):
    class Kind(models.TextChoices):
        IN = "IN", "Received"
        SALE = "SALE", "Sold"
        ADJUST = "ADJUST", "Adjusted"
        EXPIRED = "EXPIRED", "Expired"

    batch = models.ForeignKey(
        StockBatch, on_delete=models.PROTECT, related_name="movements"
    )
    sale = models.ForeignKey(
        SalesRecord,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="movements",
    )
    kind = models.CharField(max_length=10, choices=Kind.choices)
    quantity = models.DecimalField(max_digits=10, decimal_places=2)
    note = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.get_kind_display()} {self.quantity}"


class SupplierProduct(models.Model):
    """What one supplier charges for one product, and how long delivery takes."""

    supplier = models.ForeignKey(
        Supplier, on_delete=models.CASCADE, related_name="prices"
    )
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="supplier_prices"
    )
    price = models.DecimalField(max_digits=10, decimal_places=2)
    lead_time_days = models.PositiveSmallIntegerField(default=3)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["supplier", "product"], name="unique_price_per_supplier"
            )
        ]


class PurchaseOrder(models.Model):
    class Status(models.TextChoices):
        ORDERED = "ORDERED", "Ordered"
        RECEIVED = "RECEIVED", "Received"
        CANCELLED = "CANCELLED", "Cancelled"

    business = models.ForeignKey(
        Business, on_delete=models.CASCADE, related_name="orders"
    )
    supplier = models.ForeignKey(
        Supplier, on_delete=models.PROTECT, related_name="orders"
    )
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.ORDERED
    )
    ordered_at = models.DateTimeField(default=timezone.now)
    expected_date = models.DateField()
    received_date = models.DateField(null=True, blank=True)
    cancelled_by_supplier = models.BooleanField(default=False)

    class Meta:
        ordering = ["-ordered_at", "-pk"]

    @property
    def total(self):
        return sum(item.quantity_ordered * item.unit_cost for item in self.items.all())


class PurchaseOrderItem(models.Model):
    order = models.ForeignKey(
        PurchaseOrder, on_delete=models.CASCADE, related_name="items"
    )
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    quantity_ordered = models.DecimalField(max_digits=10, decimal_places=2)
    quantity_received = models.DecimalField(
        max_digits=10, decimal_places=2, default=0
    )
    unit_cost = models.DecimalField(max_digits=10, decimal_places=2)
    


class Membership(models.Model):
    """A team member of a shop. The shop owner is the Admin and has no row here."""

    class Role(models.TextChoices):
        MANAGER = "MANAGER", "Manager"
        STAFF = "STAFF", "Staff"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="membership"
    )
    business = models.ForeignKey(
        Business, on_delete=models.CASCADE, related_name="members"
    )
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STAFF)


class AuditEntry(models.Model):
    business = models.ForeignKey(Business, on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]