from django.contrib import admin

from .models import Business, Product, Supplier


@admin.register(Business)
class BusinessAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "phone")


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ("name", "business", "phone")
    list_filter = ("business",)


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "business", "unit", "reorder_level")
    list_filter = ("business", "unit")
    search_fields = ("name",)
