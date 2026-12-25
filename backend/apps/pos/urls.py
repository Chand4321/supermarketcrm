from django.urls import path
from apps.pos.views import (
    StickerResolveView, BaseCodeListCreateView, FIFOIntakeView,
    BillListCreateView, BillOwnerEditView, PrintRequestView, PrintRequestAckView,
    DeliveryQueueView, DeliveryHandoffVerifyView, ReturnCreateView,
    DayExpenseView, BlindCashCloseView, OwnerChecklistView,
    CustomerListCreateView, OwnerAnalyticsView,
)

urlpatterns = [
    path("stickers/resolve/", StickerResolveView.as_view()),
    path("base-codes/", BaseCodeListCreateView.as_view()),
    path("fifo-intake/", FIFOIntakeView.as_view()),
    path("bills/", BillListCreateView.as_view()),
    path("bills/<uuid:bill_id>/owner-edit/", BillOwnerEditView.as_view()),
    path("print-requests/", PrintRequestView.as_view()),
    path("print-requests/<uuid:req_id>/ack/", PrintRequestAckView.as_view()),
    path("deliveries/", DeliveryQueueView.as_view()),
    path("deliveries/<uuid:item_id>/handoff/", DeliveryHandoffVerifyView.as_view()),
    path("returns/", ReturnCreateView.as_view()),
    path("expenses/", DayExpenseView.as_view()),
    path("cash-close/", BlindCashCloseView.as_view()),
    path("checklist/", OwnerChecklistView.as_view()),
    path("checklist/<uuid:item_id>/", OwnerChecklistView.as_view()),
    path("customers/", CustomerListCreateView.as_view()),
    path("owner-analytics/", OwnerAnalyticsView.as_view()),
]