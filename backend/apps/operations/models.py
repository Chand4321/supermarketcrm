import uuid
from django.db import models
from apps.tenants.models import TenantModel
from apps.accounts.models import StaffMember
from apps.catalog.models import Product


class LooseToken(TenantModel):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        CONSUMED = "CONSUMED", "Billed"
        EXPIRED = "EXPIRED", "Expired"
        VOID = "VOID", "Voided"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client_uuid = models.UUIDField(unique=True, default=uuid.uuid4)
    short_code = models.CharField(max_length=10, db_index=True)
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    weight_grams = models.DecimalField(max_digits=10, decimal_places=2)
    rate_per_kg = models.DecimalField(max_digits=10, decimal_places=2)
    calculated_price = models.DecimalField(max_digits=10, decimal_places=2)
    cost_snapshot = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    packed_by = models.ForeignKey(StaffMember, on_delete=models.PROTECT)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["store", "short_code", "status"])]


class PrePackBatch(TenantModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    batch_code = models.CharField(max_length=24, db_index=True)  # e.g., MSD1000G
    weight_grams = models.PositiveIntegerField()
    qty_packed = models.PositiveIntegerField()
    qty_billed = models.PositiveIntegerField(default=0)
    packed_by = models.ForeignKey(StaffMember, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)


class Invoice(TenantModel):
    class Status(models.TextChoices):
        COMPLETED = "COMPLETED", "Completed"
        RETURNED_PARTIAL = "RETURNED_PARTIAL", "Partial Return"
        EXCHANGED = "EXCHANGED", "Exchanged"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client_uuid = models.UUIDField(unique=True, default=uuid.uuid4)
    bill_number = models.PositiveIntegerField()
    biller = models.ForeignKey(StaffMember, on_delete=models.PROTECT)
    customer_name = models.CharField(max_length=120, blank=True)
    customer_phone = models.CharField(max_length=20, blank=True)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    mrp_savings_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    extra_discount_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    grand_total = models.DecimalField(max_digits=12, decimal_places=2)
    confirmed_profit = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    pending_cost_item_count = models.PositiveIntegerField(default=0)
    reprint_count = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.COMPLETED)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("store", "bill_number")
        indexes = [models.Index(fields=["store", "-created_at"])]


class InvoiceLine(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="lines")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, null=True, blank=True)
    loose_token = models.ForeignKey(LooseToken, on_delete=models.SET_NULL, null=True, blank=True)
    item_name = models.CharField(max_length=200)
    qty = models.DecimalField(max_digits=10, decimal_places=3)
    mrp = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    purchase_cost_snapshot = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    line_total = models.DecimalField(max_digits=12, decimal_places=2)


class PaymentSplit(models.Model):
    class Mode(models.TextChoices):
        CASH = "CASH", "Cash"
        UPI = "UPI", "UPI"
        CARD = "CARD", "Card"
        KHATA = "KHATA", "Khata (Credit)"

    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="payments")
    mode = models.CharField(max_length=10, choices=Mode.choices)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    upi_verified = models.BooleanField(default=False)


class ReturnExchange(TenantModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    original_invoice = models.ForeignKey(Invoice, on_delete=models.SET_NULL, null=True, blank=True)
    processed_by = models.ForeignKey(StaffMember, on_delete=models.PROTECT)
    return_items = models.JSONField(default=list)
    exchange_items = models.JSONField(default=list)
    net_refund_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    reason = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class DeliveryOrder(TenantModel):
    class Status(models.TextChoices):
        NEW = "NEW", "New"
        PICKING = "PICKING", "Picking"
        PACKED = "PACKED", "Packed"
        OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY", "Out for Delivery"
        DELIVERED = "DELIVERED", "Delivered"
        PARTIAL_RETURN = "PARTIAL_RETURN", "Partial Return"
        FAILED = "FAILED", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    invoice = models.OneToOneField(Invoice, on_delete=models.SET_NULL, null=True, blank=True)
    customer_name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20)
    address = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW)
    picker = models.ForeignKey(StaffMember, on_delete=models.SET_NULL, null=True, blank=True, related_name="picked_orders")
    rider = models.ForeignKey(StaffMember, on_delete=models.SET_NULL, null=True, blank=True, related_name="rider_orders")
    cod_collected_cash = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    cod_collected_upi = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    handoff_settled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)