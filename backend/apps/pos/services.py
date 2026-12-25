import re
from decimal import Decimal
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from apps.pos.models import LooseBaseCode, PriceSlab, StockBatchFIFO, PrintRequest

STICKER_RE = re.compile(r"^([A-Z]+)(\d+(?:\.\d+)?)[\s-]*(\d+(?:\.\d+)?)(KG|G|ML|L|PCS)$", re.I)
LEASE_TTL_SECONDS = 60
MAX_PRINT_ATTEMPTS = 3


def parse_sticker_code(raw: str) -> dict:
    cleaned = re.sub(r"[\s\-]+", "", (raw or "").strip().upper())
    m = STICKER_RE.match(cleaned)
    if not m:
        return {
            "valid": False,
            "normalized": cleaned,
            "least_certain": "BASE_CODE",
            "warnings": ["Could not parse [BaseCode][Slab]-[Qty][Unit]; manual picker required."],
            "base_code": cleaned[:3],
            "slab_price": None,
            "qty": None,
            "unit": None,
        }
    base_code, slab_str, qty_str, unit = m.groups()
    return {
        "valid": True,
        "normalized": cleaned,
        "least_certain": "NONE",
        "warnings": [],
        "base_code": base_code,
        "slab_price": Decimal(slab_str),
        "qty": Decimal(qty_str),
        "unit": unit.upper(),
    }


@transaction.atomic
def record_fifo_intake(*, store, total_cost_paid: Decimal, qty: Decimal, unit: str,
                       price_slab: PriceSlab | None = None, product=None,
                       new_selling_price: Decimal | None = None,
                       apply_to_current_stock: bool = False) -> StockBatchFIFO:
    unit_cost = (total_cost_paid / qty).quantize(Decimal("0.0001"))
    slab_ver = price_slab.slab_version if price_slab else 1
    batch = StockBatchFIFO.objects.create(
        store=store,
        product=product,
        price_slab=price_slab,
        total_cost_paid=total_cost_paid,
        initial_qty=qty,
        remaining_qty=qty,
        unit_cost=unit_cost,
        slab_version_at_intake=slab_ver,
    )
    if price_slab:
        PriceSlab.objects.filter(pk=price_slab.pk).update(
            current_stock=F("current_stock") + qty,
            slab_version=F("slab_version") + (1 if apply_to_current_stock and new_selling_price else 0),
        )
        if apply_to_current_stock and new_selling_price is not None:
            PriceSlab.objects.filter(pk=price_slab.pk).update(slab_price=new_selling_price)
    elif product:
        Product = product.__class__
        Product.objects.filter(pk=product.pk).update(
            current_stock=F("current_stock") + qty,
            version=F("version") + 1,
        )
        if new_selling_price is not None and apply_to_current_stock:
            Product.objects.filter(pk=product.pk).update(store_price=new_selling_price)
    return batch


@transaction.atomic
def consume_fifo_batches(*, store, qty_needed: Decimal, price_slab: PriceSlab | None = None, product=None):
    """Consumes oldest batches first; returns (cost_total_or_None, cost_pending_bool)."""
    qs = StockBatchFIFO.objects.select_for_update().filter(
        store=store,
        price_slab=price_slab if price_slab else None,
        product=product if (not price_slab and product) else None,
        remaining_qty__gt=Decimal("0"),
    ).order_by("created_at")

    remaining = qty_needed
    cost_sum = Decimal("0.00")
    for batch in qs:
        if remaining <= 0:
            break
        take = min(batch.remaining_qty, remaining)
        batch.remaining_qty = batch.remaining_qty - take
        batch.save(update_fields=["remaining_qty"])
        cost_sum += take * batch.unit_cost
        remaining -= take

    if remaining > 0:
        return None, True
    return cost_sum.quantize(Decimal("0.01")), False


@transaction.atomic
def reclaim_expired_print_leases(store, target_counter: str = "Counter A"):
    cutoff = timezone.now() - timezone.timedelta(seconds=LEASE_TTL_SECONDS)
    expired = PrintRequest.objects.select_for_update().filter(
        store=store,
        target_counter=target_counter,
        state=PrintRequest.State.CLAIMED,
        claimed_at__lt=cutoff,
    )
    for req in expired:
        if req.attempt_count >= MAX_PRINT_ATTEMPTS:
            req.state = PrintRequest.State.FAILED
            req.failure_reason = "Lease expired after max 3 attempts"
        else:
            req.state = PrintRequest.State.REQUESTED
            req.claimed_at = None
        req.save(update_fields=["state", "claimed_at", "failure_reason"])