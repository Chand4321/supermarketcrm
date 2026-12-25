import uuid
from decimal import Decimal
from django.db import models
from django.db.models import Q
from apps.tenants.models import Store, TenantModel
from apps.accounts.models import StaffMember
from apps.catalog.models import Product


class LooseBaseCode(TenantModel):
    class UnitBasis(models.TextChoices):
        KG = "KG", "Per 1 KG (grams)"
        L = "L", "Per 1 L (ml)"
        NONE = "NONE", "None"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=16, db_index=True)
    name = models.CharField(max_length=120)
    unit_basis = models.CharField(max_length=8, choices=UnitBasis.choices, default=UnitBasis.KG)
    color = models.CharField(max_length=16, default="#0f766e")
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["store", "code"], name="uniq_store_base_code"),
        ]
        indexes = [models.Index(fields=["store", "code", "is_active"])]


class PriceSlab(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    base_code = models.ForeignKey(LooseBaseCode, on_delete=models.CASCADE, related_name="slabs")
    label = models.CharField(max_length=80)
    slab_price = models.DecimalField(max_digits=10, decimal_places=2)  # Per 1 KG / 1 L / unit
    mrp = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    current_stock = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal("0.000"))
    slab_version = models.PositiveIntegerField(default=1)
    selection_frequency = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["base_code", "slab_price", "is_active"]),
            models.Index(fields=["base_code", "-selection_frequency"]),
        ]

    def calculate_line_total(self, qty: Decimal, unit: str) -> Decimal:
        u = unit.upper()
        basis = self.base_code.unit_basis
        if basis == LooseBaseCode.UnitBasis.KG:
            grams = qty * Decimal("1000") if u == "KG" else qty
            return (grams * (self.slab_price / Decimal("1000"))).quantize(Decimal("0.01"))
        if basis == LooseBaseCode.UnitBasis.L:
            ml = qty * Decimal("1000") if u == "L" else qty
            return (ml * (self.slab_price / Decimal("1000"))).quantize(Decimal("0.01"))
        return (qty * self.slab_price).quantize(Decimal("0.01"))


class StockBatchFIFO(models.Model):
    """FIFO batch ledger supporting bulk intake (e.g. 100 KG for ₹3000 => ₹30/KG)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="fifo_batches")
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, blank=True)
    price_slab = models.ForeignKey(PriceSlab, on_delete=models.SET_NULL, null=True, blank=True)
    total_cost_paid = models.DecimalField(max_digits=12, decimal_places=2)
    initial_qty = models.DecimalField(max_digits=12, decimal_places=3)
    remaining_qty = models.DecimalField(max_digits=12, decimal_places=3)
    unit_cost = models.DecimalField(max_digits=12, decimal_places=4)  # Per KG/L/PCS
    slab_version_at_intake = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["store", "price_slab", "created_at"]),
            models.Index(fields=["store", "product", "created_at"]),
        ]


class Customer(TenantModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20, blank=True, db_index=True)
    address = models.TextField(blank=True)
    notes = models.CharField(max_length=255, blank=True)
    udhar_balance = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["store", "phone"])]


class Bill(TenantModel):
    class Status(models.TextChoices):
        HELD = "HELD", "Held"
        COMPLETED = "COMPLETED", "Completed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    bill_number = models.CharField(max_length=32, db_index=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.COMPLETED)
    counter_name = models.CharField(max_length=32, default="Counter A")
    biller = models.ForeignKey(StaffMember, on_delete=models.PROTECT, related_name="bills")
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True)
    version = models.PositiveIntegerField(default=1)

    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    mrp_savings = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    extra_discount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    grand_total = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))

    cash_paid = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    upi_paid = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    upi_verified = models.BooleanField(default=False)
    card_paid = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    udhar_added = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))

    reprint_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["store", "bill_number"], name="uniq_store_bill_number"),
        ]
        indexes = [models.Index(fields=["store", "counter_name", "-created_at"])]


class BillItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    bill = models.ForeignKey(Bill, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, blank=True)
    price_slab = models.ForeignKey(PriceSlab, on_delete=models.SET_NULL, null=True, blank=True)
    item_name = models.CharField(max_length=200)
    is_manual_item = models.BooleanField(default=False)
    raw_code = models.CharField(max_length=40, blank=True)
    slab_version_snapshot = models.PositiveIntegerField(null=True, blank=True)
    qty = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal("1.000"))
    unit = models.CharField(max_length=10, default="PCS")
    unit_mrp = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    fifo_cost_total = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    cost_pending = models.BooleanField(default=False)
    line_total = models.DecimalField(max_digits=12, decimal_places=2)


class PrintRequest(TenantModel):
    class State(models.TextChoices):
        REQUESTED = "REQUESTED", "Requested"
        CLAIMED = "CLAIMED", "Claimed"
        PRINTED = "PRINTED", "Printed"
        FAILED = "FAILED", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    bill = models.ForeignKey(Bill, on_delete=models.CASCADE, related_name="print_requests")
    idempotency_key = models.CharField(max_length=80)
    requested_by = models.ForeignKey(StaffMember, on_delete=models.PROTECT, related_name="print_reqs")
    requested_from_counter = models.CharField(max_length=32, default="Counter B")
    target_counter = models.CharField(max_length=32, default="Counter A")
    printed_by = models.ForeignKey(StaffMember, on_delete=models.SET_NULL, null=True, blank=True)
    is_duplicate = models.BooleanField(default=False)
    state = models.CharField(max_length=12, choices=State.choices, default=State.REQUESTED)
    attempt_count = models.PositiveSmallIntegerField(default=0)
    claimed_at = models.DateTimeField(null=True, blank=True)
    failure_reason = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["store", "idempotency_key"], name="uniq_print_idempotency"),
        ]
        indexes = [models.Index(fields=["store", "target_counter", "state", "claimed_at"])]


class DeliveryQueueItem(TenantModel):
    class HandoffStatus(models.TextChoices):
        PENDING = "PENDING", "Pending Handoff"
        VERIFIED = "VERIFIED", "Verified"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    bill = models.OneToOneField(Bill, on_delete=models.CASCADE, related_name="delivery_item")
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True)
    rider = models.ForeignKey(StaffMember, on_delete=models.SET_NULL, null=True, blank=True)
    delivery_address = models.TextField(blank=True)
    notes = models.CharField(max_length=255, blank=True)
    bill_total = models.DecimalField(max_digits=12, decimal_places=2)
    collected_cash = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    collected_upi = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    handoff_status = models.CharField(max_length=12, choices=HandoffStatus.choices, default=HandoffStatus.PENDING)
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["store", "handoff_status", "-created_at"])]


class ReturnRecord(TenantModel):
    class RefundTender(models.TextChoices):
        CASH = "CASH", "Cash"
        UPI = "UPI", "UPI"
        KHATA_CREDIT = "KHATA_CREDIT", "Khata Credit"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    counter_name = models.CharField(max_length=32, default="Counter A")
    biller = models.ForeignKey(StaffMember, on_delete=models.PROTECT)
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True)
    original_bill_ref = models.CharField(max_length=40, blank=True)
    is_no_bill_return = models.BooleanField(default=False)
    return_reason_tag = models.CharField(max_length=64, default="GENERAL")
    refund_tender = models.CharField(max_length=16, choices=RefundTender.choices)
    refund_amount = models.DecimalField(max_digits=12, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["store", "biller", "is_no_bill_return", "-created_at"])]


class DayExpense(TenantModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    counter_name = models.CharField(max_length=32, default="Counter A")
    recorded_by = models.ForeignKey(StaffMember, on_delete=models.PROTECT)
    label = models.CharField(max_length=120)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)


class CounterCashClose(TenantModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    counter_name = models.CharField(max_length=32)
    close_date = models.DateField()
    opening_float = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    expected_cash = models.DecimalField(max_digits=12, decimal_places=2)
    counted_cash = models.DecimalField(max_digits=12, decimal_places=2)
    variance = models.DecimalField(max_digits=12, decimal_places=2)
    closed_by = models.ForeignKey(StaffMember, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["store", "counter_name", "close_date"], name="uniq_counter_close"),
        ]


class OwnerExpenseChecklistItem(TenantModel):
    class Source(models.TextChoices):
        OWNER_BANK_UPI = "OWNER_BANK_UPI", "Owner Bank/UPI"
        COUNTER_CASH = "COUNTER_CASH", "Counter Cash"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=140)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    due_date = models.DateField()
    is_paid = models.BooleanField(default=False)
    source = models.CharField(max_length=16, choices=Source.choices, default=Source.OWNER_BANK_UPI)


class DailyDigestLog(TenantModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    close_date = models.DateField()
    attempts = models.PositiveSmallIntegerField(default=0)
    sent_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["store", "close_date"], name="uniq_store_digest_date"),
        ]

        