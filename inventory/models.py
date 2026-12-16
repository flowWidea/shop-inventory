from django.conf import settings
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models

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
    unit = models.CharField(max_length=3, choices=Unit.choices, default=Unit.PIECE)
    reorder_level = models.DecimalField(
        max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["business", "name"], name="unique_product_per_business"
            )
        ]

    def __str__(self):
        return self.name
