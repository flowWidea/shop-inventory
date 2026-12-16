from django.urls import path

from . import sales_views, views

urlpatterns = [
    path("", views.product_list, name="product_list"),
    path("stock/receive/", views.receive_stock_view, name="receive_stock"),
    path("stock/expiring/", views.expiry_list, name="expiry_list"),
    path("sales/new/", sales_views.record_sale_view, name="record_sale"),
    path("sales/", sales_views.sales_list, name="sales_list"),
]