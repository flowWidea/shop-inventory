from django.urls import path
from .team_views import audit_log, team
from .forecast_views import forecast_page
from .recommend_views import suggestion_page
from .insight_views import alerts_page
from . import product_views, purchasing_views, sales_views, views, dashboard
from .report_views import import_page, order_pdf, report_page
from .assistant_views import assistant_page
from .settings_views import settings_page

urlpatterns = [
    path("settings/", settings_page, name="business_settings"),
    path("assistant/", assistant_page, name="assistant"),
    path("reports/", report_page, name="reports"),
    path("reports/<str:kind>/", report_page, name="report"),
    path("import/", import_page, name="import_products"),
    path("orders/<int:pk>/pdf/", order_pdf, name="order_pdf"),
    path("team/", team, name="team"),
    path("audit/", audit_log, name="audit_log"),
    path("suggestions/", suggestion_page, name="suggestions"),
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
    path("alerts/", alerts_page, name="alerts"),
]