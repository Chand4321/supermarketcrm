from rest_framework import serializers
from apps.pos.models import (
    LooseBaseCode, PriceSlab, StockBatchFIFO, Customer,
    Bill, BillItem, PrintRequest, DeliveryQueueItem,
    ReturnRecord, DayExpense, CounterCashClose, OwnerExpenseChecklistItem,
)


def is_owner_or_manager(request) -> bool:
    staff = getattr(request.user, "staff_profile", None)
    return bool(staff and staff.role in ("OWNER", "MANAGER"))


class PriceSlabSerializer(serializers.ModelSerializer):
    class Meta:
        model = PriceSlab
        fields = [
            "id", "label", "slab_price", "mrp", "current_stock",
            "slab_version", "selection_frequency", "is_active", "updated_at",
        ]


class LooseBaseCodeSerializer(serializers.ModelSerializer):
    slabs = PriceSlabSerializer(many=True, read_only=True)

    class Meta:
        model = LooseBaseCode
        fields = ["id", "code", "name", "unit_basis", "color", "is_active", "slabs"]


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = ["id", "name", "phone", "address", "notes", "udhar_balance", "updated_at"]


class BillItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = BillItem
        fields = [
            "id", "product", "price_slab", "item_name", "is_manual_item",
            "raw_code", "slab_version_snapshot", "qty", "unit", "unit_mrp",
            "fifo_cost_total", "cost_pending", "line_total",
        ]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        req = self.context.get("request")
        if req and not is_owner_or_manager(req):
            data.pop("fifo_cost_total", None)
            data.pop("cost_pending", None)
        return data


class BillSerializer(serializers.ModelSerializer):
    items = BillItemSerializer(many=True, read_only=True)
    biller_code = serializers.CharField(source="biller.staff_code", read_only=True)
    customer_name = serializers.CharField(source="customer.name", read_only=True, default="")

    class Meta:
        model = Bill
        fields = [
            "id", "bill_number", "status", "counter_name", "biller_code",
            "customer", "customer_name", "version", "subtotal", "mrp_savings",
            "extra_discount", "grand_total", "cash_paid", "upi_paid",
            "upi_verified", "card_paid", "udhar_added", "reprint_count",
            "created_at", "updated_at", "items",
        ]


class PrintRequestSerializer(serializers.ModelSerializer):
    bill_number = serializers.CharField(source="bill.bill_number", read_only=True)
    grand_total = serializers.DecimalField(source="bill.grand_total", max_digits=12, decimal_places=2, read_only=True)
    requested_by_code = serializers.CharField(source="requested_by.staff_code", read_only=True)

    class Meta:
        model = PrintRequest
        fields = [
            "id", "bill", "bill_number", "grand_total", "idempotency_key",
            "requested_by_code", "requested_from_counter", "target_counter",
            "is_duplicate", "state", "attempt_count", "claimed_at",
            "failure_reason", "created_at",
        ]


class DeliveryQueueItemSerializer(serializers.ModelSerializer):
    bill_number = serializers.CharField(source="bill.bill_number", read_only=True)
    customer_name = serializers.CharField(source="customer.name", read_only=True, default="")
    customer_phone = serializers.CharField(source="customer.phone", read_only=True, default="")

    class Meta:
        model = DeliveryQueueItem
        fields = [
            "id", "bill", "bill_number", "customer", "customer_name",
            "customer_phone", "rider", "delivery_address", "notes",
            "bill_total", "collected_cash", "collected_upi",
            "handoff_status", "verified_at", "created_at",
        ]


class ReturnRecordSerializer(serializers.ModelSerializer):
    biller_code = serializers.CharField(source="biller.staff_code", read_only=True)

    class Meta:
        model = ReturnRecord
        fields = [
            "id", "counter_name", "biller_code", "customer",
            "original_bill_ref", "is_no_bill_return", "return_reason_tag",
            "refund_tender", "refund_amount", "created_at",
        ]


class DayExpenseSerializer(serializers.ModelSerializer):
    class Meta:
        model = DayExpense
        fields = ["id", "counter_name", "label", "amount", "created_at"]


class CounterCashCloseSerializer(serializers.ModelSerializer):
    class Meta:
        model = CounterCashClose
        fields = [
            "id", "counter_name", "close_date", "opening_float",
            "expected_cash", "counted_cash", "variance", "created_at",
        ]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        req = self.context.get("request")
        if req and not is_owner_or_manager(req):
            # Blind close privacy wall: hide expected cash & variance from billers
            data.pop("expected_cash", None)
            data.pop("variance", None)
        return data


class OwnerExpenseChecklistSerializer(serializers.ModelSerializer):
    class Meta:
        model = OwnerExpenseChecklistItem
        fields = ["id", "title", "amount", "due_date", "is_paid", "source"]


class StockBatchFIFOSerializer(serializers.ModelSerializer):
    class Meta:
        model = StockBatchFIFO
        fields = [
            "id", "product", "price_slab", "total_cost_paid", "initial_qty",
            "remaining_qty", "unit_cost", "slab_version_at_intake", "created_at",
        ]