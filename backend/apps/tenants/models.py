import uuid
from django.db import models


def default_feature_flags():
    return {
        "enable_gst": False,
        "enable_khata": True,
        "enable_expiry": False,
        "enable_delivery": True,
        "enable_queue_buster": True,
        "enable_manager": False,
    }


class Store(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=150)
    store_code = models.SlugField(
        max_length=40,
        unique=True,
        help_text="Short unique code used at login (e.g., shree-ram-mart)",
    )
    tagline = models.CharField(max_length=160, blank=True, default="Smart Supermarket")
    phone = models.CharField(max_length=20, blank=True)
    address = models.TextField(blank=True)
    gstin = models.CharField(max_length=20, blank=True)

    # UPI & 11 PM Digest
    upi_vpa = models.CharField(max_length=100, blank=True, help_text="e.g., store@upi")
    upi_payee_name = models.CharField(max_length=120, blank=True)
    digest_email = models.EmailField(blank=True)
    digest_hour = models.PositiveSmallIntegerField(default=23)
    timezone = models.CharField(max_length=50, default="Asia/Kolkata")

    # SaaS Control Plane Limits & Flags
    is_active = models.BooleanField(default=True)
    max_billers = models.PositiveSmallIntegerField(default=3)
    max_packers = models.PositiveSmallIntegerField(default=2)
    max_riders = models.PositiveSmallIntegerField(default=1)
    flags = models.JSONField(default=default_feature_flags)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.name} ({self.store_code})"


class TenantModel(models.Model):
    """Abstract base for strict multi-tenant isolation."""
    store = models.ForeignKey(Store, on_delete=models.CASCADE, db_index=True)

    class Meta:
        abstract = True