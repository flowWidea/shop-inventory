from django.urls import path

from .forecast_views import forecast_page

from . import product_views, purchasing_views, sales_views, views, dashboard

urlpatterns = [
    path("forecast/", forecast_page, name="forecast"),
    path("", views.product_list, name="product_list"),
    path("products/new/", product_views.product_edit, name="product_add"),
    path("products/<int:pk>/edit/", product_views.product_edit, name="product_edit"),
    path("stock/receive/", views.receive_stock_view, name="receive_stock"),
    path("stock/expiring/", views.expiry_list, name="expiry_list"),
    path("sales/new/", sales_views.record_sale_view, name="record_sale"),
    path("sales/", sales_views.sales_list, name="sales_list"),
    path("suppliers/", purchasing_views.supplier_list, name="supplier_list"),
    path("suppliers/new/", purchasing_views.supplier_add, name="supplier_add"),
    path(
        "suppliers/<int:pk>/",
        purchasing_views.supplier_detail,
        name="supplier_detail",
    ),
    path("orders/", purchasing_views.order_list, name="order_list"),
    path("orders/new/", purchasing_views.order_create, name="order_create"),
    path("orders/<int:pk>/", purchasing_views.order_detail, name="order_detail"),
    path(
        "orders/<int:pk>/cancel/",
        purchasing_views.order_cancel,
        name="order_cancel",
    ),
    path("stock/write-off/", views.write_off_view, name="write_off"),
    path("dashboard/", dashboard.dashboard, name="dashboard"),
]