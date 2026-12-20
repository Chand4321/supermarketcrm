import requests
from decimal import Decimal
from django.db.models import Q
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import StaffMember
from apps.accounts.permissions import IsActiveStaff, get_staff
from apps.catalog.models import Product
from apps.trust.models import AuditLog, ExceptionInboxItem


def serialize_product(p: Product, include_cost: bool = False):
    data = {
        "id": str(p.id),
        "name": p.name,
        "brand": p.brand,
        "category": p.category,
        "aliases": p.aliases,
        "barcode": p.barcode or "",
        "unit_type": p.unit_type,
        "pack_size_label": p.pack_size_label,
        "is_loose": p.is_loose,
        "is_pouch_staple": p.is_pouch_staple,
        "pouch_code": p.pouch_code,
        "pouch_color": p.pouch_color,
        "pouch_weights_g": p.pouch_weights_g,
        "mrp": str(p.mrp) if p.mrp is not None else "",
        "store_price": str(p.store_price),
        "gst_rate": str(p.gst_rate),
        "current_stock": str(p.current_stock),
        "low_stock_threshold": str(p.low_stock_threshold),
        "version": p.version,
        "updated_at": p.updated_at.isoformat(),
    }
    if include_cost:
        data["purchase_cost"] = str(p.purchase_cost) if p.purchase_cost is not None else ""
    return data


def to_decimal(val, default=None):
    if val is None or str(val).strip() == "":
        return default
    return Decimal(str(val).strip())

class BarcodeLookupView(APIView):
    """
    1. Checks this store's catalog first.
    2. Checks shared GlobalBarcode memory.
    3. Queries OpenFoodFacts (with proper User-Agent & 6s timeout).
    """
    permission_classes = [IsActiveStaff]

    def get(self, request, barcode):
        staff = get_staff(request)
        code = barcode.strip()
        include_cost = staff.role in (StaffMember.Role.OWNER, StaffMember.Role.MANAGER)

        # 1. Store catalog
        existing = Product.objects.filter(store=staff.store, barcode=code, is_active=True).first()
        if existing:
            return Response({
                "found": True,
                "source": "store",
                "product": serialize_product(existing, include_cost=include_cost),
            })

        # 2. Shared non-price barcode memory
        global_hit = GlobalBarcode.objects.filter(barcode=code).first()
        if global_hit:
            return Response({
                "found": True,
                "source": "global",
                "suggestion": {
                    "barcode": code,
                    "name": global_hit.name,
                    "brand": global_hit.brand,
                    "pack_size_label": global_hit.pack_size_label,
                    "unit_type": global_hit.unit_type,
                    "category": global_hit.category or "General",
                },
            })

        # 3. OpenFoodFacts API v2 (proper User-Agent + 6s timeout)
        try:
            url = f"https://world.openfoodfacts.org/api/v2/product/{code}.json"
            resp = requests.get(
                url,
                params={"fields": "product_name,product_name_en,generic_name,brands,quantity"},
                headers={"User-Agent": "KiranaSmartPOS/1.0 (support@kiranasmart.local)"},
                timeout=6.0,
            )
            if resp.status_code == 200:
                payload = resp.json()
                if payload.get("status") == 1 and payload.get("product"):
                    prod = payload["product"]
                    raw_name = (
                        prod.get("product_name")
                        or prod.get("product_name_en")
                        or prod.get("generic_name")
                        or ""
                    ).strip()
                    brand = (prod.get("brands") or "").split(",")[0].strip()
                    qty = (prod.get("quantity") or "").strip()
                    if raw_name:
                        full_name = (
                            f"{brand} {raw_name}".strip()
                            if brand and brand.lower() not in raw_name.lower()
                            else raw_name
                        )
                        # Cache in GlobalBarcode so next scan is instant
                        GlobalBarcode.objects.update_or_create(
                            barcode=code,
                            defaults={
                                "name": full_name,
                                "brand": brand,
                                "pack_size_label": qty,
                            },
                        )
                        return Response({
                            "found": True,
                            "source": "internet",
                            "suggestion": {
                                "barcode": code,
                                "name": full_name,
                                "brand": brand,
                                "pack_size_label": qty,
                                "category": "General",
                            },
                        })
        except requests.RequestException:
            pass

        return Response({"found": False, "source": "none", "barcode": code})

class ProductListCreateView(APIView):
    permission_classes = [IsActiveStaff]

    def get(self, request):
        staff = get_staff(request)
        include_cost = staff.role in (StaffMember.Role.OWNER, StaffMember.Role.MANAGER)
        qs = Product.objects.filter(store=staff.store, is_active=True)

        q = (request.GET.get("q") or "").strip()
        if q:
            qs = qs.filter(
                Q(name__icontains=q)
                | Q(aliases__icontains=q)
                | Q(barcode__icontains=q)
                | Q(pouch_code__icontains=q)
            )

        since = request.GET.get("since")
        if since:
            qs = qs.filter(updated_at__gt=since)

        qs = qs.order_by("-updated_at")[:500]
        return Response([serialize_product(p, include_cost=include_cost) for p in qs])

    def post(self, request):
        staff = get_staff(request)
        if staff.role not in (StaffMember.Role.OWNER, StaffMember.Role.MANAGER):
            return Response({"detail": "Only Owner or Manager can add products."}, status=status.HTTP_403_FORBIDDEN)

        name = (request.data.get("name") or "").strip()
        store_price = to_decimal(request.data.get("store_price"))
        if not name or store_price is None:
            return Response({"detail": "Product Name and Store Price are required."}, status=status.HTTP_400_BAD_REQUEST)

        barcode = (request.data.get("barcode") or "").strip() or None
        if barcode and Product.objects.filter(store=staff.store, barcode=barcode).exists():
            return Response({"detail": "A product with this barcode already exists in your store."}, status=status.HTTP_400_BAD_REQUEST)

        product = Product.objects.create(
            store=staff.store,
            name=name,
            brand=(request.data.get("brand") or "").strip(),
            category=(request.data.get("category") or "General").strip(),
            aliases=(request.data.get("aliases") or "").strip(),
            barcode=barcode,
            unit_type=request.data.get("unit_type") or Product.UnitType.PCS,
            pack_size_label=(request.data.get("pack_size_label") or "").strip(),
            is_loose=bool(request.data.get("is_loose", False)),
            is_pouch_staple=bool(request.data.get("is_pouch_staple", False)),
            pouch_code=(request.data.get("pouch_code") or "").strip().upper(),
            pouch_color=(request.data.get("pouch_color") or "#f97316").strip(),
            pouch_weights_g=request.data.get("pouch_weights_g") or [],
            purchase_cost=to_decimal(request.data.get("purchase_cost")),
            mrp=to_decimal(request.data.get("mrp")),
            store_price=store_price,
            gst_rate=to_decimal(request.data.get("gst_rate"), Decimal("0")),
            current_stock=to_decimal(request.data.get("current_stock"), Decimal("0")),
            low_stock_threshold=to_decimal(request.data.get("low_stock_threshold"), Decimal("5")),
            price_updated_by_role=staff.role,
        )

        data = serialize_product(product, include_cost=True)
        AuditLog.objects.create(
            store=staff.store,
            actor=staff,
            action="PRODUCT_CREATE",
            entity_type="Product",
            entity_id=str(product.id),
            after_json=data,
        )
        return Response(data, status=status.HTTP_201_CREATED)


class ProductDetailView(APIView):
    permission_classes = [IsActiveStaff]

    def patch(self, request, product_id):
        staff = get_staff(request)
        if staff.role not in (StaffMember.Role.OWNER, StaffMember.Role.MANAGER):
            return Response({"detail": "Only Owner or Manager can edit products."}, status=status.HTTP_403_FORBIDDEN)

        try:
            product = Product.objects.get(id=product_id, store=staff.store)
        except Product.DoesNotExist:
            return Response({"detail": "Product not found."}, status=status.HTTP_404_NOT_FOUND)

        before = serialize_product(product, include_cost=True)

        # Zero Silent Overwrites: Owner's price is authoritative
        base_version = request.data.get("base_version")
        incoming_price = to_decimal(request.data.get("store_price"))
        price_conflict = (
            base_version is not None
            and int(base_version) < product.version
            and incoming_price is not None
            and incoming_price != product.store_price
            and product.price_updated_by_role == StaffMember.Role.OWNER
            and staff.role != StaffMember.Role.OWNER
        )

        if price_conflict:
            ExceptionInboxItem.objects.create(
                store=staff.store,
                category="PRICE_CONFLICT",
                summary=f"Conflict on {product.name}: {staff.name} tried to save ₹{incoming_price} while Owner price is ₹{product.store_price}",
                payload={"product_id": str(product.id), "attempted_price": str(incoming_price), "authoritative_price": str(product.store_price)},
            )
        elif incoming_price is not None:
            product.store_price = incoming_price
            product.price_updated_by_role = staff.role

        for field in ["name", "brand", "category", "aliases", "unit_type", "pack_size_label", "pouch_code", "pouch_color"]:
            if field in request.data:
                setattr(product, field, str(request.data[field] or "").strip())

        for bool_field in ["is_loose", "is_pouch_staple", "is_active"]:
            if bool_field in request.data:
                setattr(product, bool_field, bool(request.data[bool_field]))

        if "purchase_cost" in request.data:
            product.purchase_cost = to_decimal(request.data.get("purchase_cost"))
        if "mrp" in request.data:
            product.mrp = to_decimal(request.data.get("mrp"))
        if "current_stock" in request.data:
            product.current_stock = to_decimal(request.data.get("current_stock"), product.current_stock)

        product.version += 1
        product.save()

        after = serialize_product(product, include_cost=True)
        AuditLog.objects.create(
            store=staff.store,
            actor=staff,
            action="PRODUCT_UPDATE",
            entity_type="Product",
            entity_id=str(product.id),
            before_json=before,
            after_json=after,
        )
        return Response({"product": after, "price_conflict_flagged": price_conflict})
    def delete(self, request, product_id):
        staff = get_staff(request)
        if staff.role not in (StaffMember.Role.OWNER, StaffMember.Role.MANAGER):
            return Response(
                {"detail": "Only Owner or Manager can delete products."},
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            product = Product.objects.get(id=product_id, store=staff.store)
        except Product.DoesNotExist:
            return Response({"detail": "Product not found."}, status=status.HTTP_404_NOT_FOUND)

        before = serialize_product(product, include_cost=True)
        product.is_active = False
        product.version += 1
        product.save()

        AuditLog.objects.create(
            store=staff.store,
            actor=staff,
            action="PRODUCT_ARCHIVE",
            entity_type="Product",
            entity_id=str(product.id),
            before_json=before,
            after_json={"is_active": False},
        )
        return Response({"deleted": True, "id": str(product.id)})