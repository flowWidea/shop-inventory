from django.urls import path

from . import product_views, sales_views, views

urlpatterns = [
    path("", views.product_list, name="product_list"),
    path("products/new/", product_views.product_edit, name="product_add"),
    path("products/<int:pk>/edit/", product_views.product_edit, name="product_edit"),
    path("stock/receive/", views.receive_stock_view, name="receive_stock"),
    path("stock/expiring/", views.expiry_list, name="expiry_list"),
    path("sales/new/", sales_views.record_sale_view, name="record_sale"),
    path("sales/", sales_views.sales_list, name="sales_list"),
]