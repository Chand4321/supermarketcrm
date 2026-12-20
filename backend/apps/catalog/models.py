import uuid
from django.db import models
from apps.tenants.models import TenantModel


class Product(TenantModel):
    class UnitType(models.TextChoices):
        PCS = "PCS", "Pieces / Pack"
        KG = "KG", "Kilogram (Loose)"
        G = "G", "Gram"
        L = "L", "Litre"
        ML = "ML", "Millilitre"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=200)
    brand = models.CharField(max_length=120, blank=True)
    category = models.CharField(max_length=100, blank=True, default="General")
    aliases = models.TextField(blank=True, help_text="Phonetic/local search words: sakar chini sugar")
    barcode = models.CharField(max_length=64, blank=True, null=True, db_index=True)
    unit_type = models.CharField(max_length=10, choices=UnitType.choices, default=UnitType.PCS)
    pack_size_label = models.CharField(max_length=50, blank=True, help_text="e.g., 500g, 1L, 10 pcs")
    is_loose = models.BooleanField(default=False)

    # Pouch 2-Tap Rush Config (MSD | MGD | CND | RCB1 | BSN | MYD)
    is_pouch_staple = models.BooleanField(default=False)
    pouch_code = models.CharField(max_length=12, blank=True, db_index=True)
    pouch_color = models.CharField(max_length=16, blank=True, default="#f97316")
    pouch_weights_g = models.JSONField(default=list, blank=True, help_text="e.g. [250, 500, 1000]")
    sales_velocity = models.PositiveIntegerField(default=0)

    # Three Price Anchors (purchase_cost nullable => 'Cost Pending' in nightly profit)
    purchase_cost = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    mrp = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    store_price = models.DecimalField(max_digits=10, decimal_places=2)
    gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)

    # Stock & Offline Conflict Control
    current_stock = models.DecimalField(max_digits=12, decimal_places=3, default=0)
    low_stock_threshold = models.DecimalField(max_digits=10, decimal_places=3, default=5)
    version = models.PositiveIntegerField(default=1)
    price_updated_by_role = models.CharField(max_length=15, default="OWNER")
    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["store", "barcode"]),
            models.Index(fields=["store", "is_pouch_staple", "-sales_velocity"]),
            models.Index(fields=["store", "updated_at"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["store", "barcode"],
                condition=models.Q(barcode__isnull=False) & ~models.Q(barcode=""),
                name="unique_store_barcode",
            )
        ]

    def __str__(self):
        return f"{self.name} (₹{self.store_price})"


class GlobalBarcode(models.Model):
    """Shared non-price barcode memory across tenants (prices/costs stay private)."""
    barcode = models.CharField(max_length=64, unique=True, db_index=True)
    name = models.CharField(max_length=200)
    brand = models.CharField(max_length=120, blank=True)
    category = models.CharField(max_length=100, blank=True, default="General")
    pack_size_label = models.CharField(max_length=50, blank=True)
    unit_type = models.CharField(max_length=10, default="PCS")
    weight_grams = models.PositiveIntegerField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.barcode} -> {self.name}"