import uuid
from django.db import models
from django.contrib.auth.models import User
from django.contrib.auth.hashers import make_password, check_password
from apps.tenants.models import TenantModel


class StaffMember(TenantModel):
    class Role(models.TextChoices):
        OWNER = "OWNER", "Store Owner"
        MANAGER = "MANAGER", "Store Manager"
        BILLER = "BILLER", "Biller / Cashier"
        PACKER = "PACKER", "Packer / Floor Staff"
        RIDER = "RIDER", "Delivery Rider"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # Linked Django user for JWT auth
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="staff_profile")
    staff_code = models.CharField(max_length=20, help_text="Login ID inside store, e.g. OWNER, B1, P1, R1")
    name = models.CharField(max_length=100)
    phone = models.CharField(max_length=20, blank=True)
    role = models.CharField(max_length=15, choices=Role.choices)
    pin_hash = models.CharField(max_length=128)
    is_active = models.BooleanField(default=True)
    offline_code_start = models.PositiveIntegerField(default=100)
    offline_code_end = models.PositiveIntegerField(default=499)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("store", "staff_code")
        indexes = [models.Index(fields=["store", "role", "is_active"])]

    def set_pin(self, raw_pin: str):
        self.pin_hash = make_password(str(raw_pin))

    def check_pin(self, raw_pin: str) -> bool:
        return check_password(str(raw_pin), self.pin_hash)

    def __str__(self):
        return f"{self.store.store_code} | {self.staff_code} ({self.role})"