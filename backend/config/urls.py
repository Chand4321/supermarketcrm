from django.contrib import admin
from django.urls import path, include
from apps.accounts.views import StaffLoginView, StaffListCreateView, StaffDetailView
from apps.tenants.views import PublicStoreLookupView, MyStoreSettingsView
from apps.catalog.views import BarcodeLookupView, ProductListCreateView, ProductDetailView

urlpatterns = [
    path("admin/", admin.site.urls),

    # Auth & Multi-ID Staff
    path("api/auth/login/", StaffLoginView.as_view()),
    path("api/accounts/staff/", StaffListCreateView.as_view()),
    path("api/accounts/staff/<uuid:staff_id>/", StaffDetailView.as_view()),

    # Store Info & Owner Settings
    path("api/tenants/public/<slug:store_code>/", PublicStoreLookupView.as_view()),
    path("api/tenants/my-store/", MyStoreSettingsView.as_view()),

    # Catalog & Internet Barcode Lookup
    path("api/catalog/lookup-barcode/<str:barcode>/", BarcodeLookupView.as_view()),
    path("api/catalog/products/", ProductListCreateView.as_view()),
    path("api/catalog/products/<uuid:product_id>/", ProductDetailView.as_view()),
    path("api/pos/", include("apps.pos.urls")),
]