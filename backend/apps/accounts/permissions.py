from rest_framework.permissions import BasePermission
from apps.accounts.models import StaffMember


def get_staff(request):
    if not request.user or not request.user.is_authenticated:
        return None
    return getattr(request.user, "staff_profile", None)


class IsActiveStaff(BasePermission):
    def has_permission(self, request, view):
        staff = get_staff(request)
        return bool(staff and staff.is_active and staff.store.is_active)


class IsStoreOwner(BasePermission):
    def has_permission(self, request, view):
        staff = get_staff(request)
        return bool(
            staff
            and staff.is_active
            and staff.store.is_active
            and staff.role == StaffMember.Role.OWNER
        )