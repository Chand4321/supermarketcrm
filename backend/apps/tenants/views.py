from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.tenants.models import Store
from apps.accounts.permissions import IsStoreOwner, get_staff
from apps.accounts.views import serialize_store
from apps.trust.models import AuditLog


class PublicStoreLookupView(APIView):
    """Lets the login screen show the prospect's own Store Name & Tagline."""
    permission_classes = [AllowAny]

    def get(self, request, store_code):
        try:
            store = Store.objects.get(store_code__iexact=store_code.strip(), is_active=True)
        except Store.DoesNotExist:
            return Response({"detail": "Store not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response({
            "name": store.name,
            "store_code": store.store_code,
            "tagline": store.tagline,
        })


class MyStoreSettingsView(APIView):
    """Owner-only: view and edit their own store profile & feature flags."""
    permission_classes = [IsStoreOwner]

    def get(self, request):
        owner = get_staff(request)
        return Response(serialize_store(owner.store))

    def patch(self, request):
        owner = get_staff(request)
        store = owner.store
        before = serialize_store(store)

        editable_fields = [
            "name", "tagline", "phone", "address", "gstin",
            "upi_vpa", "upi_payee_name", "digest_email",
        ]
        for field in editable_fields:
            if field in request.data:
                setattr(store, field, str(request.data[field] or "").strip())

        if isinstance(request.data.get("flags"), dict):
            merged = dict(store.flags or {})
            merged.update(request.data["flags"])
            store.flags = merged

        store.save()
        after = serialize_store(store)
        AuditLog.objects.create(
            store=store,
            actor=owner,
            action="STORE_SETTINGS_UPDATE",
            entity_type="Store",
            entity_id=str(store.id),
            before_json=before,
            after_json=after,
        )
        return Response(after)