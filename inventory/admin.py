from django.contrib import admin

from .models import (
    Business,
    Product,
    SalesRecord,
    StockBatch,
    StockMovement,
    Supplier,
    Sale,
)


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


class ReadOnlyAdmin(admin.ModelAdmin):
    """Stock changes must go through services.py so the ledger stays correct."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(StockBatch)
class StockBatchAdmin(ReadOnlyAdmin):
    list_display = ("product", "quantity", "unit_cost", "expiry_date", "supplier")


@admin.register(StockMovement)
class StockMovementAdmin(ReadOnlyAdmin):
    list_display = ("batch", "kind", "quantity", "created_at") 
    
    
    


@admin.register(SalesRecord)
class SalesRecordAdmin(ReadOnlyAdmin):
    list_display = ("product", "quantity", "unit_price", "sold_at")
    




@admin.register(Sale)
class SaleAdmin(ReadOnlyAdmin):
    list_display = ("number", "business", "total", "payment_method", "status", "created_at")