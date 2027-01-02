from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.utils import timezone

phone_validator = RegexValidator(r"^\d{10}$", "Enter a 10-digit phone number.")
pan_validator = RegexValidator(r"^\d{9}$", "Enter a 9-digit PAN or VAT number.")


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
    address = models.CharField(max_length=200, blank=True)
    pan_vat = models.CharField(max_length=9, blank=True, validators=[pan_validator])
    min_order_qty = models.DecimalField(
        max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    payment_terms = models.CharField(max_length=60, blank=True)
    email = models.EmailField(blank=True)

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
    purchase_price = models.DecimalField(
        max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    selling_price = models.DecimalField(
        max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    image = models.ImageField(upload_to="products/", blank=True)
    shelf_life_days = models.PositiveSmallIntegerField(
        "Shelf life in days", null=True, blank=True,
        help_text="For vegetables and other food that spoils in days. Leave blank if there is no expiry date.",
    )
    unit = models.CharField(max_length=3, choices=Unit.choices, default=Unit.PIECE)
    
    @property
    def margin_percent(self):
        """Profit as a share of the selling price, or None if no price is set."""
        if not self.selling_price:
            return None
        return round((self.selling_price - self.purchase_price) / self.selling_price * 100, 1)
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
    batch_number = models.CharField(max_length=40, blank=True)
    manufactured_on = models.DateField(null=True, blank=True)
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




class Sale(models.Model):
    """One receipt. Its lines are SalesRecord rows."""

    class Payment(models.TextChoices):
        CASH = "CASH", "Cash"
        DIGITAL = "DIGITAL", "Digital payment"

    class Status(models.TextChoices):
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name="sales")
    number = models.CharField(max_length=20)
    sold_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    payment_method = models.CharField(max_length=10, choices=Payment.choices)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.COMPLETED)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    discount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    vat_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    vat_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    created_at = models.DateTimeField(default=timezone.now)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(fields=["business", "number"], name="unique_sale_number")
        ]

    def __str__(self):
        return self.number




class SalesRecord(models.Model):
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="sales")
    quantity = models.DecimalField(max_digits=10, decimal_places=2)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    sold_at = models.DateTimeField(default=timezone.now)
    invoice = models.ForeignKey(
        Sale, null=True, blank=True, on_delete=models.PROTECT, related_name="lines"
    )
    cancelled = models.BooleanField(default=False)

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
        RETURN = "RETURN", "Returned"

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
        


class BusinessSettings(models.Model):
    """Per-shop settings. The VAT rate starts at 0 and must be set by the owner."""

    business = models.OneToOneField(
        Business, on_delete=models.CASCADE, related_name="settings"
    )
    pan_vat_number = models.CharField(max_length=9, blank=True, validators=[pan_validator])
    address = models.CharField(max_length=200, blank=True)
    currency_symbol = models.CharField(max_length=8, default="Rs")
    vat_rate = models.DecimalField(
        max_digits=5, decimal_places=2, default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    expiry_far_days = models.PositiveSmallIntegerField(default=60)
    expiry_mid_days = models.PositiveSmallIntegerField(default=30)
    expiry_near_days = models.PositiveSmallIntegerField(default=7)
    notify_low_stock = models.BooleanField("Low and out-of-stock notices", default=True)
    notify_risk = models.BooleanField("Stockout risk notices", default=True)
    notify_expiry = models.BooleanField("Expiry notices", default=True)
    notify_overdue = models.BooleanField("Overdue order notices", default=True)
    email_alerts = models.BooleanField("Also email new notices", default=False)
    alert_email = models.EmailField(
        "Email address for alerts", blank=True,
        help_text="New notices are emailed here. If left empty, the owner account's email is used.",
    )
    
    notify_received = models.BooleanField("Goods received notices", default=True)
    notify_back_in_stock = models.BooleanField("Back in stock notices", default=True)
    email_daily_summary = models.BooleanField("Email a daily stock summary", default=False)
    email_weekly_valuation = models.BooleanField("Email a weekly inventory valuation report", default=False)
    email_orders_to_suppliers = models.BooleanField(
        "Email new purchase orders to suppliers", default=False,
        help_text="Only suppliers that have an email address saved are emailed.",
    )

    class Meta:
        verbose_name_plural = "business settings"
        


class GoodsReceipt(models.Model):
    """One delivery against a purchase order. An order can have several."""

    order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name="receipts")
    received_at = models.DateTimeField(default=timezone.now)
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["-received_at", "-pk"]


class GoodsReceiptItem(models.Model):
    receipt = models.ForeignKey(GoodsReceipt, on_delete=models.CASCADE, related_name="items")
    item = models.ForeignKey(PurchaseOrderItem, on_delete=models.PROTECT, related_name="receipt_lines")
    quantity_good = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    quantity_damaged = models.DecimalField(max_digits=10, decimal_places=2, default=0)


class Notification(models.Model):
    """A stored in-app notice. The key stops the same notice being created twice."""

    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=20)
    message = models.CharField(max_length=200)
    key = models.CharField(max_length=80)
    created_at = models.DateTimeField(default=timezone.now)
    read_at = models.DateTimeField(null=True, blank=True)
    email_status = models.CharField(max_length=10, blank=True)  # "", "sent" or "failed"
    email_attempts = models.PositiveSmallIntegerField(default=0)
    subject = models.CharField(max_length=160, blank=True)  # email subject for this notice
    group = models.CharField(max_length=80, blank=True)  # for example the product category

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(fields=["business", "key"], name="unique_notification_key")
        ]
        
        
        



class RecommendationLog(models.Model):
    """An AI order suggestion the owner approved, with the reasons shown at the time."""

    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name="recommendations")
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    supplier_name = models.CharField(max_length=120)
    order = models.ForeignKey(PurchaseOrder, null=True, on_delete=models.SET_NULL, related_name="+")
    explanation = models.TextField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at", "-pk"]


class MonthlyReport(models.Model):
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name="monthly_reports")
    month = models.CharField(max_length=7)
    language = models.CharField(max_length=2)
    text = models.TextField()
    source = models.CharField(max_length=80)
    generated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["business", "month", "language"], name="one_report_per_month")
        ]


class AiCall(models.Model):
    """One request sent to the AI service. Used to enforce a daily limit."""

    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name="ai_calls")
    created_at = models.DateTimeField(default=timezone.now)
    
    
    
class EmailLog(models.Model):
    """Remembers which once-a-day or once-a-week emails were sent, so none is sent twice."""

    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name="email_logs")
    key = models.CharField(max_length=80)
    sent_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["business", "key"], name="unique_email_log_key")
        ]