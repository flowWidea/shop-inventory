from django.urls import path

from . import views

urlpatterns = [
    path("", views.product_list, name="product_list"),
    path("stock/receive/", views.receive_stock_view, name="receive_stock"),
    path("stock/expiring/", views.expiry_list, name="expiry_list"),
]