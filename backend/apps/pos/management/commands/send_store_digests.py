from datetime import datetime
from zoneinfo import ZoneInfo
from django.core.mail import send_mail
from django.core.management.base import BaseCommand
from django.db import IntegrityError, transaction
from django.db.models import Sum, Count, Q
from django.utils import timezone
from apps.tenants.models import Store
from apps.pos.models import Bill, ReturnRecord, DayExpense, DeliveryQueueItem, DailyDigestLog


class Command(BaseCommand):
    help = "Send idempotent HTML close-time email digests per store (no PDF attachments)."

    def handle(self, *args, **options):
        now_utc = timezone.now()
        for store in Store.objects.filter(is_active=True).exclude(digest_email=""):
            tz = ZoneInfo(store.timezone or "Asia/Kolkata")
            local_now = now_utc.astimezone(tz)
            close_hour = getattr(store, "digest_hour", 23)
            if local_now.hour < close_hour:
                continue

            close_date = local_now.date()
            try:
                with transaction.atomic():
                    log = DailyDigestLog.objects.create(store=store, close_date=close_date)
            except IntegrityError:
                existing = DailyDigestLog.objects.filter(store=store, close_date=close_date).first()
                if existing and (existing.sent_at or existing.attempts >= 3):
                    continue
                log = existing

            start_dt = datetime.combine(close_date, datetime.min.time(), tzinfo=tz)
            end_dt = datetime.combine(close_date, datetime.max.time(), tzinfo=tz)

            bills = Bill.objects.filter(store=store, status=Bill.Status.COMPLETED, created_at__range=(start_dt, end_dt))
            agg = bills.aggregate(
                sales=Sum("grand_total"),
                count=Count("id"),
                cash=Sum("cash_paid"),
                upi_verified=Sum("upi_paid", filter=Q(upi_verified=True)),
                upi_unverified=Sum("upi_paid", filter=Q(upi_verified=False)),
                udhar=Sum("udhar_added"),
            )
            refunds = ReturnRecord.objects.filter(store=store, created_at__range=(start_dt, end_dt)).aggregate(total=Sum("refund_amount"))["total"] or 0
            expenses = DayExpense.objects.filter(store=store, created_at__range=(start_dt, end_dt)).aggregate(total=Sum("amount"))["total"] or 0
            pending_handoffs = DeliveryQueueItem.objects.filter(store=store, handoff_status=DeliveryQueueItem.HandoffStatus.PENDING).count()

            html = (
                f"<h3>{store.name} — Close Digest ({close_date})</h3>"
                f"<p>Sales: <b>₹{agg['sales'] or 0}</b> ({agg['count']} bills)</p>"
                f"<p>Cash: ₹{agg['cash'] or 0} | UPI Verified: ₹{agg['upi_verified'] or 0} | "
                f"UPI Unverified: <b>₹{agg['upi_unverified'] or 0}</b> | Udhar: ₹{agg['udhar'] or 0}</p>"
                f"<p>Refunds: ₹{refunds} | Day Expenses: ₹{expenses} | Pending Rider Handoffs: <b>{pending_handoffs}</b></p>"
            )

            log.attempts += 1
            try:
                recipients = [e.strip() for e in store.digest_email.split(",") if e.strip()]
                send_mail(
                    subject=f"[{store.store_code}] Close Digest {close_date}",
                    message=html,
                    from_email=None,
                    recipient_list=recipients,
                    html_message=html,
                    fail_silently=False,
                )
                log.sent_at = timezone.now()
                log.last_error = ""
            except Exception as exc:
                log.last_error = str(exc)[:500]
            log.save()