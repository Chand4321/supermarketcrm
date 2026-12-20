from django.contrib.auth.models import User
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from apps.tenants.models import Store
from apps.accounts.models import StaffMember
from apps.accounts.permissions import IsStoreOwner, get_staff
from apps.trust.models import AuditLog


def serialize_store(store: Store):
    return {
        "id": str(store.id),
        "name": store.name,
        "store_code": store.store_code,
        "tagline": store.tagline,
        "phone": store.phone,
        "address": store.address,
        "gstin": store.gstin,
        "upi_vpa": store.upi_vpa,
        "upi_payee_name": store.upi_payee_name,
        "digest_email": store.digest_email,
        "flags": store.flags,
        "limits": {
            "max_billers": store.max_billers,
            "max_packers": store.max_packers,
            "max_riders": store.max_riders,
        },
    }


def serialize_staff(staff: StaffMember):
    return {
        "id": str(staff.id),
        "staff_code": staff.staff_code,
        "name": staff.name,
        "phone": staff.phone,
        "role": staff.role,
        "is_active": staff.is_active,
        "offline_code_range": [staff.offline_code_start, staff.offline_code_end],
    }


class StaffLoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        store_code = (request.data.get("store_code") or "").strip().lower()
        staff_code = (request.data.get("staff_code") or "").strip().upper()
        pin = str(request.data.get("pin") or "").strip()

        if not store_code or not staff_code or not pin:
            return Response(
                {"detail": "Store code, Staff ID, and PIN are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            store = Store.objects.get(store_code__iexact=store_code, is_active=True)
        except Store.DoesNotExist:
            return Response({"detail": "Store not found or suspended."}, status=status.HTTP_404_NOT_FOUND)

        try:
            staff = StaffMember.objects.select_related("user").get(
                store=store, staff_code__iexact=staff_code, is_active=True
            )
        except StaffMember.DoesNotExist:
            return Response({"detail": "Invalid Staff ID or inactive account."}, status=status.HTTP_401_UNAUTHORIZED)

        if not staff.check_pin(pin):
            return Response({"detail": "Incorrect PIN."}, status=status.HTTP_401_UNAUTHORIZED)

        refresh = RefreshToken.for_user(staff.user)
        return Response({
            "access": str(refresh.access_token),
            "refresh": str(refresh),
            "store": serialize_store(store),
            "staff": serialize_staff(staff),
        })


class StaffListCreateView(APIView):
    """Owner-only: list and add staff with seat-limit enforcement."""
    permission_classes = [IsStoreOwner]

    def get(self, request):
        owner = get_staff(request)
        members = StaffMember.objects.filter(store=owner.store).order_by("role", "staff_code")
        return Response([serialize_staff(m) for m in members])

    def post(self, request):
        owner = get_staff(request)
        store = owner.store

        staff_code = (request.data.get("staff_code") or "").strip().upper()
        name = (request.data.get("name") or "").strip()
        phone = (request.data.get("phone") or "").strip()
        role = (request.data.get("role") or "").strip().upper()
        pin = str(request.data.get("pin") or "").strip()

        if not staff_code or not name or not role or len(pin) < 4:
            return Response(
                {"detail": "staff_code, name, role, and a 4+ digit PIN are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if role not in dict(StaffMember.Role.choices) or role == StaffMember.Role.OWNER:
            return Response({"detail": "Invalid staff role."}, status=status.HTTP_400_BAD_REQUEST)

        # Enforce SaaS seat limits
        active_count = StaffMember.objects.filter(store=store, role=role, is_active=True).count()
        limits = {
            StaffMember.Role.BILLER: store.max_billers,
            StaffMember.Role.PACKER: store.max_packers,
            StaffMember.Role.RIDER: store.max_riders,
        }
        if role in limits and active_count >= limits[role]:
            return Response(
                {"detail": f"Seat limit reached: max {limits[role]} active {role}(s) allowed."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if StaffMember.objects.filter(store=store, staff_code=staff_code).exists():
            return Response({"detail": f"Staff ID '{staff_code}' already exists."}, status=status.HTTP_400_BAD_REQUEST)

        # Auto-assign non-overlapping offline loose-code range for packers
        code_start, code_end = 100, 499
        if role == StaffMember.Role.PACKER and active_count == 1:
            code_start, code_end = 500, 899

        username = f"{store.store_code}__{staff_code}"
        user, _ = User.objects.get_or_create(username=username)
        user.set_unusable_password()
        user.save()

        member = StaffMember(
            store=store,
            user=user,
            staff_code=staff_code,
            name=name,
            phone=phone,
            role=role,
            offline_code_start=code_start,
            offline_code_end=code_end,
        )
        member.set_pin(pin)
        member.save()

        AuditLog.objects.create(
            store=store,
            actor=owner,
            action="STAFF_CREATE",
            entity_type="StaffMember",
            entity_id=str(member.id),
            after_json=serialize_staff(member),
        )
        return Response(serialize_staff(member), status=status.HTTP_201_CREATED)


class StaffDetailView(APIView):
    """Owner-only: update staff name/PIN/active status."""
    permission_classes = [IsStoreOwner]

    def patch(self, request, staff_id):
        owner = get_staff(request)
        try:
            member = StaffMember.objects.get(id=staff_id, store=owner.store)
        except StaffMember.DoesNotExist:
            return Response({"detail": "Staff not found."}, status=status.HTTP_404_NOT_FOUND)

        before = serialize_staff(member)
        if "name" in request.data:
            member.name = request.data["name"].strip()
        if "phone" in request.data:
            member.phone = request.data["phone"].strip()
        if "is_active" in request.data and member.role != StaffMember.Role.OWNER:
            member.is_active = bool(request.data["is_active"])
        if request.data.get("pin"):
            member.set_pin(str(request.data["pin"]).strip())
        member.save()

        AuditLog.objects.create(
            store=owner.store,
            actor=owner,
            action="STAFF_UPDATE",
            entity_type="StaffMember",
            entity_id=str(member.id),
            before_json=before,
            after_json=serialize_staff(member),
        )
        return Response(serialize_staff(member))