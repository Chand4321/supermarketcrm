from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo
from django.db import transaction
from django.db.models import F, Sum, Count, Q
from django.forms.models import model_to_dict
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.models import Product
from apps.pos.models import (
    LooseBaseCode, PriceSlab, StockBatchFIFO, Customer,
    Bill, BillItem, PrintRequest, DeliveryQueueItem,
    ReturnRecord, DayExpense, CounterCashClose, OwnerExpenseChecklistItem,
)
from apps.pos.serializers import (
    LooseBaseCodeSerializer, PriceSlabSerializer, StockBatchFIFOSerializer,
    CustomerSerializer, BillSerializer, PrintRequestSerializer,
    DeliveryQueueItemSerializer, ReturnRecordSerializer, DayExpenseSerializer,
    CounterCashCloseSerializer, OwnerExpenseChecklistSerializer,
)
from apps.pos.services import (
    parse_sticker_code, record_fifo_intake, consume_fifo_batches,
    reclaim_expired_print_leases, MAX_PRINT_ATTEMPTS,
)
from apps.trust.models import AuditLog


def staff_of(request):
    return request.user.staff_profile


def require_owner(request):
    staff = staff_of(request)
    return staff.role in ("OWNER", "MANAGER")


def write_audit(store, actor, action, entity_type, entity_id, before=None, after=None):
    AuditLog.objects.create(
        store=store,
        actor=actor,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        before_json=before or {},
        after_json=after or {},
    )


class StickerResolveView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        staff = staff_of(request)
        raw = request.data.get("code", "")
        parsed = parse_sticker_code(raw)
        if not parsed["valid"]:
            codes = list(LooseBaseCode.objects.filter(store=staff.store, is_active=True).values_list("code", flat=True))
            return Response({"parsed": parsed, "candidates": [], "base_codes": codes})

        family = LooseBaseCode.objects.filter(store=staff.store, code=parsed["base_code"], is_active=True).first()
        if not family:
            parsed["valid"] = False
            parsed["least_certain"] = "BASE_CODE"
            parsed["warnings"] = [f"Unknown base code {parsed['base_code']}."]
            return Response({"parsed": parsed, "candidates": []})

        slabs = list(
            PriceSlab.objects.filter(base_code=family, slab_price=parsed["slab_price"], is_active=True)
            .order_by("-selection_frequency", "label")
        )
        if not slabs:
            parsed["valid"] = False
            parsed["least_certain"] = "SLAB"
            parsed["warnings"] = [f"No active slab ₹{parsed['slab_price']} under {family.code}."]
            return Response({
                "parsed": parsed,
                "family": LooseBaseCodeSerializer(family).data,
                "candidates": [],
            })

        qty = parsed["qty"]
        unit = parsed["unit"]
        candidates = []
        for s in slabs:
            candidates.append({
                "slab_id": str(s.id),
                "base_code": family.code,
                "unit_basis": family.unit_basis,
                "label": s.label,
                "slab_price": str(s.slab_price),
                "slab_version": s.slab_version,
                "selection_frequency": s.selection_frequency,
                "line_total": str(s.calculate_line_total(qty, unit)),
            })
        return Response({"parsed": parsed, "candidates": candidates})


class BaseCodeListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        staff = staff_of(request)
        qs = LooseBaseCode.objects.filter(store=staff.store, is_active=True).prefetch_related("slabs")
        return Response(LooseBaseCodeSerializer(qs, many=True).data)

    def post(self, request):
        staff = staff_of(request)
        if not require_owner(request):
            return Response({"detail": "Owner only."}, status=403)
        slabs_data = request.data.get("slabs") or []
        if not slabs_data:
            return Response({"detail": "At least one PriceSlab is mandatory."}, status=400)
        with transaction.atomic():
            fam = LooseBaseCode.objects.create(
                store=staff.store,
                code=request.data["code"].strip().upper(),
                name=request.data["name"].strip(),
                unit_basis=request.data.get("unit_basis", "KG"),
                color=request.data.get("color", "#0f766e"),
            )
            for sl in slabs_data:
                PriceSlab.objects.create(
                    base_code=fam,
                    label=sl["label"],
                    slab_price=Decimal(str(sl["slab_price"])),
                    mrp=Decimal(str(sl["mrp"])) if sl.get("mrp") else None,
                )
            write_audit(staff.store, staff, "BASE_CODE_CREATE", "LooseBaseCode", fam.id, after={"code": fam.code})
        return Response(LooseBaseCodeSerializer(fam).data, status=201)


class FIFOIntakeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        staff = staff_of(request)
        if not require_owner(request):
            return Response({"detail": "Owner only."}, status=403)
        batches = StockBatchFIFO.objects.filter(store=staff.store).order_by("-created_at")[:100]
        return Response(StockBatchFIFOSerializer(batches, many=True).data)

    def post(self, request):
        staff = staff_of(request)
        if not require_owner(request):
            return Response({"detail": "Owner only."}, status=403)
        slab = PriceSlab.objects.filter(id=request.data.get("price_slab_id"), base_code__store=staff.store).first()
        prod = Product.objects.filter(id=request.data.get("product_id"), store=staff.store).first()
        if not slab and not prod:
            return Response({"detail": "Provide price_slab_id or product_id."}, status=400)
        new_price = Decimal(str(request.data["new_selling_price"])) if request.data.get("new_selling_price") else None
        batch = record_fifo_intake(
            store=staff.store,
            total_cost_paid=Decimal(str(request.data["total_cost_paid"])),
            qty=Decimal(str(request.data["qty"])),
            unit=request.data.get("unit", "KG"),
            price_slab=slab,
            product=prod,
            new_selling_price=new_price,
            apply_to_current_stock=bool(request.data.get("apply_to_current_stock", False)),
        )
        write_audit(
            staff.store, staff, "FIFO_INTAKE", "StockBatchFIFO", batch.id,
            after={"unit_cost": str(batch.unit_cost), "qty": str(batch.initial_qty)},
        )
        return Response(StockBatchFIFOSerializer(batch).data, status=201)


class BillListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        staff = staff_of(request)
        status_filter = request.query_params.get("status")
        qs = Bill.objects.filter(store=staff.store).prefetch_related("items").order_by("-created_at")
        if status_filter:
            qs = qs.filter(status=status_filter)
        return Response(BillSerializer(qs[:150], many=True, context={"request": request}).data)

    def post(self, request):
        staff = staff_of(request)
        data = request.data
        items = data.get("items") or []
        bill_status = data.get("status", Bill.Status.COMPLETED)

        with transaction.atomic():
            seq = Bill.objects.filter(store=staff.store).count() + 1
            customer = None
            if data.get("customer_id"):
                customer = Customer.objects.select_for_update().filter(
                    id=data["customer_id"], store=staff.store
                ).first()

            bill = Bill.objects.create(
                store=staff.store,
                bill_number=f"{staff.store.store_code}-{seq:05d}",
                status=bill_status,
                counter_name=data.get("counter_name", "Counter A"),
                biller=staff,
                customer=customer,
                subtotal=Decimal(str(data.get("subtotal", "0.00"))),
                mrp_savings=Decimal(str(data.get("mrp_savings", "0.00"))),
                extra_discount=Decimal(str(data.get("extra_discount", "0.00"))),
                grand_total=Decimal(str(data.get("grand_total", "0.00"))),
                cash_paid=Decimal(str(data.get("cash_paid", "0.00"))),
                upi_paid=Decimal(str(data.get("upi_paid", "0.00"))),
                upi_verified=bool(data.get("upi_verified", False)),
                card_paid=Decimal(str(data.get("card_paid", "0.00"))),
                udhar_added=Decimal(str(data.get("udhar_added", "0.00"))),
            )

            for row in items:
                slab = None
                prod = None
                if row.get("price_slab_id"):
                    slab = PriceSlab.objects.select_for_update().filter(
                        id=row["price_slab_id"], base_code__store=staff.store
                    ).first()
                if row.get("product_id"):
                    prod = Product.objects.select_for_update().filter(
                        id=row["product_id"], store=staff.store
                    ).first()

                qty = Decimal(str(row["qty"]))
                fifo_cost, cost_pending = (None, True)
                if bill_status == Bill.Status.COMPLETED and not row.get("is_manual_item"):
                    if slab:
                        PriceSlab.objects.filter(pk=slab.pk).update(
                            current_stock=F("current_stock") - qty,
                            selection_frequency=F("selection_frequency") + 1,
                        )
                        fifo_cost, cost_pending = consume_fifo_batches(store=staff.store, qty_needed=qty, price_slab=slab)
                    elif prod:
                        Product.objects.filter(pk=prod.pk).update(
                            current_stock=F("current_stock") - qty,
                            sales_velocity=F("sales_velocity") + 1,
                        )
                        fifo_cost, cost_pending = consume_fifo_batches(store=staff.store, qty_needed=qty, product=prod)

                BillItem.objects.create(
                    bill=bill,
                    product=prod,
                    price_slab=slab,
                    item_name=row["item_name"],
                    is_manual_item=bool(row.get("is_manual_item", False)),
                    raw_code=row.get("raw_code", ""),
                    slab_version_snapshot=slab.slab_version if slab else None,
                    qty=qty,
                    unit=row.get("unit", "PCS"),
                    unit_mrp=Decimal(str(row["unit_mrp"])) if row.get("unit_mrp") else None,
                    fifo_cost_total=fifo_cost,
                    cost_pending=cost_pending if not row.get("is_manual_item") else True,
                    line_total=Decimal(str(row["line_total"])),
                )

            if bill_status == Bill.Status.COMPLETED and customer and bill.udhar_added > 0:
                Customer.objects.filter(pk=customer.pk).update(udhar_balance=F("udhar_balance") + bill.udhar_added)

            write_audit(staff.store, staff, "BILL_CREATE", "Bill", bill.id, after={"bill_number": bill.bill_number, "total": str(bill.grand_total)})

        return Response(BillSerializer(bill, context={"request": request}).data, status=201)


class BillOwnerEditView(APIView):
    """Owner-only direct bill edit with optimistic version check + immutable AuditLog."""
    permission_classes = [IsAuthenticated]

    def patch(self, request, bill_id):
        staff = staff_of(request)
        if not require_owner(request):
            return Response({"detail": "Only owner can directly edit completed bills."}, status=403)
        with transaction.atomic():
            bill = Bill.objects.select_for_update().filter(id=bill_id, store=staff.store).first()
            if not bill:
                return Response({"detail": "Not found."}, status=404)
            expected_ver = int(request.data.get("version", bill.version))
            if bill.version != expected_ver:
                return Response(
                    {"detail": "Conflict", "server_version": bill.version, "server_total": str(bill.grand_total)},
                    status=409,
                )
            before = model_to_dict(bill, fields=["grand_total", "cash_paid", "upi_paid", "upi_verified", "udhar_added"])
            for k in ("grand_total", "cash_paid", "upi_paid", "udhar_added"):
                if k in request.data:
                    setattr(bill, k, Decimal(str(request.data[k])))
            if "upi_verified" in request.data:
                bill.upi_verified = bool(request.data["upi_verified"])
            bill.version += 1
            bill.save()
            after = model_to_dict(bill, fields=["grand_total", "cash_paid", "upi_paid", "upi_verified", "udhar_added"])
            write_audit(staff.store, staff, "BILL_OWNER_EDIT", "Bill", bill.id, before=before, after=after)
        return Response(BillSerializer(bill, context={"request": request}).data)


class PrintRequestView(APIView):
    """Silent/idempotent Counter B -> Counter A print relay + lease reclaim."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        staff = staff_of(request)
        target = request.query_params.get("target_counter", "Counter A")
        reclaim_expired_print_leases(staff.store, target)
        qs = PrintRequest.objects.filter(
            store=staff.store, target_counter=target, state=PrintRequest.State.REQUESTED
        ).order_by("created_at")
        return Response(PrintRequestSerializer(qs, many=True).data)

    def post(self, request):
        staff = staff_of(request)
        bill = Bill.objects.filter(id=request.data["bill_id"], store=staff.store).first()
        if not bill:
            return Response({"detail": "Bill not found."}, status=404)
        idem_key = request.data.get("idempotency_key") or f"{bill.id}-{request.data.get('requested_from_counter', 'Counter B')}"
        existing = PrintRequest.objects.filter(store=staff.store, idempotency_key=idem_key).first()
        if existing:
            return Response(PrintRequestSerializer(existing).data)

        is_dup = bill.reprint_count > 0 or PrintRequest.objects.filter(bill=bill, state=PrintRequest.State.PRINTED).exists()
        req_obj = PrintRequest.objects.create(
            store=staff.store,
            bill=bill,
            idempotency_key=idem_key,
            requested_by=staff,
            requested_from_counter=request.data.get("requested_from_counter", "Counter B"),
            target_counter=request.data.get("target_counter", "Counter A"),
            is_duplicate=is_dup,
        )
        return Response(PrintRequestSerializer(req_obj).data, status=201)


class PrintRequestAckView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, req_id):
        staff = staff_of(request)
        action = request.data.get("action", "CLAIM")
        with transaction.atomic():
            req_obj = PrintRequest.objects.select_for_update().filter(id=req_id, store=staff.store).first()
            if not req_obj:
                return Response({"detail": "Not found."}, status=404)
            if action == "CLAIM":
                req_obj.state = PrintRequest.State.CLAIMED
                req_obj.claimed_at = timezone.now()
                req_obj.attempt_count += 1
                req_obj.printed_by = staff
            elif action == "PRINTED":
                req_obj.state = PrintRequest.State.PRINTED
                req_obj.claimed_at = None
                Bill.objects.filter(pk=req_obj.bill_id).update(reprint_count=F("reprint_count") + (1 if req_obj.is_duplicate else 0))
                write_audit(staff.store, staff, "THERMAL_PRINT", "Bill", req_obj.bill_id, after={"duplicate": req_obj.is_duplicate})
            elif action == "FAILED":
                req_obj.failure_reason = request.data.get("reason", "Printer error")
                req_obj.state = PrintRequest.State.FAILED if req_obj.attempt_count >= MAX_PRINT_ATTEMPTS else PrintRequest.State.REQUESTED
                req_obj.claimed_at = None
            req_obj.save()
        return Response(PrintRequestSerializer(req_obj).data)


class DeliveryQueueView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        staff = staff_of(request)
        qs = DeliveryQueueItem.objects.filter(store=staff.store).order_by("-created_at")
        return Response(DeliveryQueueItemSerializer(qs, many=True).data)

    def post(self, request):
        staff = staff_of(request)
        bill = Bill.objects.filter(id=request.data["bill_id"], store=staff.store).first()
        if not bill:
            return Response({"detail": "Bill not found."}, status=404)
        customer = None
        if request.data.get("customer_id"):
            customer = Customer.objects.filter(id=request.data["customer_id"], store=staff.store).first()
        item, _ = DeliveryQueueItem.objects.get_or_create(
            store=staff.store,
            bill=bill,
            defaults={
                "customer": customer or bill.customer,
                "delivery_address": request.data.get("delivery_address", ""),
                "notes": request.data.get("notes", ""),
                "bill_total": bill.grand_total,
            },
        )
        return Response(DeliveryQueueItemSerializer(item).data, status=201)


class DeliveryHandoffVerifyView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, item_id):
        staff = staff_of(request)
        item = DeliveryQueueItem.objects.filter(id=item_id, store=staff.store).first()
        if not item:
            return Response({"detail": "Not found."}, status=404)
        if "collected_cash" in request.data:
            item.collected_cash = Decimal(str(request.data["collected_cash"]))
        if "collected_upi" in request.data:
            item.collected_upi = Decimal(str(request.data["collected_upi"]))
        if request.data.get("verify"):
            if not require_owner(request):
                return Response({"detail": "Only owner can verify rider handoff."}, status=403)
            item.handoff_status = DeliveryQueueItem.HandoffStatus.VERIFIED
            item.verified_at = timezone.now()
        item.save()
        return Response(DeliveryQueueItemSerializer(item).data)


class ReturnCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        staff = staff_of(request)
        tender = request.data["refund_tender"]
        amount = Decimal(str(request.data["refund_amount"]))
        customer = None
        if request.data.get("customer_id"):
            customer = Customer.objects.filter(id=request.data["customer_id"], store=staff.store).first()
        if tender == ReturnRecord.RefundTender.KHATA_CREDIT and not customer:
            return Response({"detail": "KHATA_CREDIT requires selecting a customer."}, status=400)

        with transaction.atomic():
            rec = ReturnRecord.objects.create(
                store=staff.store,
                counter_name=request.data.get("counter_name", "Counter A"),
                biller=staff,
                customer=customer,
                original_bill_ref=request.data.get("original_bill_ref", ""),
                is_no_bill_return=not bool(request.data.get("original_bill_ref")),
                return_reason_tag=request.data.get("return_reason_tag", "GENERAL"),
                refund_tender=tender,
                refund_amount=amount,
            )
            if customer and tender == ReturnRecord.RefundTender.KHATA_CREDIT:
                Customer.objects.filter(pk=customer.pk).update(udhar_balance=F("udhar_balance") - amount)
            write_audit(staff.store, staff, "DIRECT_RETURN", "ReturnRecord", rec.id, after={"tender": tender, "amount": str(amount)})
        return Response(ReturnRecordSerializer(rec).data, status=201)


class DayExpenseView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        staff = staff_of(request)
        qs = DayExpense.objects.filter(store=staff.store).order_by("-created_at")[:100]
        return Response(DayExpenseSerializer(qs, many=True).data)

    def post(self, request):
        staff = staff_of(request)
        exp = DayExpense.objects.create(
            store=staff.store,
            counter_name=request.data.get("counter_name", "Counter A"),
            recorded_by=staff,
            label=request.data["label"],
            amount=Decimal(str(request.data["amount"])),
        )
        write_audit(staff.store, staff, "DAY_EXPENSE", "DayExpense", exp.id, after={"amount": str(exp.amount)})
        return Response(DayExpenseSerializer(exp).data, status=201)


class BlindCashCloseView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        staff = staff_of(request)
        counter = request.data.get("counter_name", "Counter A")
        tz = ZoneInfo(staff.store.timezone or "Asia/Kolkata")
        today = timezone.now().astimezone(tz).date()
        opening = Decimal(str(request.data.get("opening_float", "0.00")))
        counted = Decimal(str(request.data["counted_cash"]))

        start_dt = datetime.combine(today, datetime.min.time(), tzinfo=tz)
        end_dt = datetime.combine(today, datetime.max.time(), tzinfo=tz)

        cash_sales = Bill.objects.filter(
            store=staff.store, counter_name=counter, status=Bill.Status.COMPLETED, created_at__range=(start_dt, end_dt)
        ).aggregate(s=Sum("cash_paid"))["s"] or Decimal("0.00")
        cash_refunds = ReturnRecord.objects.filter(
            store=staff.store, counter_name=counter, refund_tender="CASH", created_at__range=(start_dt, end_dt)
        ).aggregate(s=Sum("refund_amount"))["s"] or Decimal("0.00")
        day_expenses = DayExpense.objects.filter(
            store=staff.store, counter_name=counter, created_at__range=(start_dt, end_dt)
        ).aggregate(s=Sum("amount"))["s"] or Decimal("0.00")

        expected = opening + cash_sales - cash_refunds - day_expenses
        close_obj, _ = CounterCashClose.objects.update_or_create(
            store=staff.store,
            counter_name=counter,
            close_date=today,
            defaults={
                "opening_float": opening,
                "expected_cash": expected,
                "counted_cash": counted,
                "variance": counted - expected,
                "closed_by": staff,
            },
        )
        write_audit(staff.store, staff, "BLIND_CASH_CLOSE", "CounterCashClose", close_obj.id, after={"counter": counter, "counted": str(counted)})
        return Response(CounterCashCloseSerializer(close_obj, context={"request": request}).data)


class OwnerChecklistView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        staff = staff_of(request)
        if not require_owner(request):
            return Response({"detail": "Owner only."}, status=403)
        qs = OwnerExpenseChecklistItem.objects.filter(store=staff.store).order_by("is_paid", "due_date")
        return Response(OwnerExpenseChecklistSerializer(qs, many=True).data)

    def post(self, request):
        staff = staff_of(request)
        if not require_owner(request):
            return Response({"detail": "Owner only."}, status=403)
        item = OwnerExpenseChecklistItem.objects.create(
            store=staff.store,
            title=request.data["title"],
            amount=Decimal(str(request.data["amount"])),
            due_date=request.data["due_date"],
            source=request.data.get("source", "OWNER_BANK_UPI"),
        )
        return Response(OwnerExpenseChecklistSerializer(item).data, status=201)

    def patch(self, request, item_id):
        staff = staff_of(request)
        if not require_owner(request):
            return Response({"detail": "Owner only."}, status=403)
        item = OwnerExpenseChecklistItem.objects.filter(id=item_id, store=staff.store).first()
        if not item:
            return Response({"detail": "Not found."}, status=404)
        if "is_paid" in request.data:
            item.is_paid = bool(request.data["is_paid"])
        item.save()
        return Response(OwnerExpenseChecklistSerializer(item).data)


class CustomerListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        staff = staff_of(request)
        qs = Customer.objects.filter(store=staff.store).order_by("name")
        return Response(CustomerSerializer(qs, many=True).data)

    def post(self, request):
        staff = staff_of(request)
        c = Customer.objects.create(
            store=staff.store,
            name=request.data["name"],
            phone=request.data.get("phone", ""),
            address=request.data.get("address", ""),
            notes=request.data.get("notes", ""),
        )
        return Response(CustomerSerializer(c).data, status=201)


class OwnerAnalyticsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        staff = staff_of(request)
        if not require_owner(request):
            return Response({"detail": "Owner only."}, status=403)

        period = request.query_params.get("period", "day")
        counter = request.query_params.get("counter", "ALL")
        tz = ZoneInfo(staff.store.timezone or "Asia/Kolkata")
        now_local = timezone.now().astimezone(tz)
        days = {"day": 1, "week": 7, "month": 30}.get(period, 1)
        start_dt = (now_local - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)

        bills = Bill.objects.filter(store=staff.store, status=Bill.Status.COMPLETED, created_at__gte=start_dt)
        if counter != "ALL":
            bills = bills.filter(counter_name=counter)

        agg = bills.aggregate(
            revenue=Sum("grand_total"),
            mrp_savings=Sum("mrp_savings"),
            extra_discounts=Sum("extra_discount"),
            cash_sales=Sum("cash_paid"),
            upi_verified=Sum("upi_paid", filter=Q(upi_verified=True)),
            upi_unverified=Sum("upi_paid", filter=Q(upi_verified=False)),
            udhar_issued=Sum("udhar_added"),
        )

        items_qs = BillItem.objects.filter(bill__in=bills)
        fifo_cost = items_qs.filter(cost_pending=False).aggregate(c=Sum("fifo_cost_total"))["c"] or Decimal("0.00")
        confirmed_rev = items_qs.filter(cost_pending=False).aggregate(r=Sum("line_total"))["r"] or Decimal("0.00")
        pending_count = items_qs.filter(cost_pending=True).count()

        pending_handoff = DeliveryQueueItem.objects.filter(
            store=staff.store, handoff_status=DeliveryQueueItem.HandoffStatus.PENDING
        ).aggregate(t=Sum("bill_total"))["t"] or Decimal("0.00")

        no_bill_flags = list(
            ReturnRecord.objects.filter(store=staff.store, is_no_bill_return=True, created_at__gte=start_dt)
            .values("biller__staff_code")
            .annotate(count=Count("id"))
            .order_by("-count")
        )

        product_rows = []
        for row in items_qs.values("item_name", "bill__counter_name").annotate(
            qty_sold=Sum("qty"), revenue=Sum("line_total")
        ).order_by("-revenue")[:25]:
            product_rows.append({
                "item_name": row["item_name"],
                "counter_name": row["bill__counter_name"],
                "bucket": "hourly (today)" if period == "day" else f"{period}ly",
                "qty_sold": str(row["qty_sold"]),
                "revenue": str(row["revenue"]),
            })

        idle_cutoff = now_local - timedelta(days=30)
        sold_prod_ids = set(BillItem.objects.filter(bill__store=staff.store, created_at__gte=idle_cutoff).values_list("product_id", flat=True))
        dead_stock = [
            {"name": p.name, "days_idle": 30}
            for p in Product.objects.filter(store=staff.store, is_active=True).exclude(id__in=sold_prod_ids)[:15]
        ]

        return Response({
            "revenue": str(agg["revenue"] or Decimal("0.00")),
            "confirmed_profit": str((confirmed_rev - fifo_cost).quantize(Decimal("0.01"))),
            "cost_pending_items": pending_count,
            "mrp_savings": str(agg["mrp_savings"] or Decimal("0.00")),
            "extra_discounts": str(agg["extra_discounts"] or Decimal("0.00")),
            "cash_sales": str(agg["cash_sales"] or Decimal("0.00")),
            "upi_verified": str(agg["upi_verified"] or Decimal("0.00")),
            "upi_unverified": str(agg["upi_unverified"] or Decimal("0.00")),
            "udhar_issued": str(agg["udhar_issued"] or Decimal("0.00")),
            "pending_rider_handoff": str(pending_handoff),
            "no_bill_returns_flagged": [
                {"biller_code": r["biller__staff_code"], "count": r["count"]} for r in no_bill_flags
            ],
            "product_profile": product_rows,
            "dead_stock": dead_stock,
        })