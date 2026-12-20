from decimal import Decimal
from django.core.management.base import BaseCommand
from apps.tenants.models import Store
from apps.catalog.models import Product

STARTER_ITEMS = [
    ("Masoor Dal Pouch", "MSD", "#ef4444", [250, 500, 1000], True, "KG", "masoor dal lal masur"),
    ("Moong Dal Pouch", "MGD", "#eab308", [250, 500, 1000], True, "KG", "moong dal mug"),
    ("Chana Dal Pouch", "CND", "#f59e0b", [250, 500, 1000], True, "KG", "chana dal bengal gram"),
    ("Rice Basmati / Kolam", "RCB1", "#64748b", [1000, 5000], True, "KG", "chawal rice kolam basmati"),
    ("Besan Pouch", "BSN", "#f97316", [250, 500, 1000], True, "KG", "besan gram flour"),
    ("Maida / Sooji Pouch", "MYD", "#0ea5e9", [500, 1000], True, "KG", "maida rava sooji suji"),
    ("Sugar (Loose)", "", "#ffffff", [500, 1000], True, "KG", "chini sakar shakkar sugar"),
    ("Salt (Pack)", "", "#ffffff", [], False, "PCS", "namak salt tata"),
]


class Command(BaseCommand):
    help = "Seed starter kirana staples and pouch shortcuts for a store"

    def add_arguments(self, parser):
        parser.add_argument("--store", required=True, help="store_code")

    def handle(self, *args, **options):
        store = Store.objects.get(store_code=options["store"].strip().lower())
        created_count = 0
        for name, pouch_code, color, weights, is_loose, unit_type, aliases in STARTER_ITEMS:
            _, created = Product.objects.get_or_create(
                store=store,
                name=name,
                defaults={
                    "aliases": aliases,
                    "unit_type": unit_type,
                    "is_loose": is_loose,
                    "is_pouch_staple": bool(pouch_code),
                    "pouch_code": pouch_code,
                    "pouch_color": color,
                    "pouch_weights_g": weights,
                    "store_price": Decimal("0.00"),
                    "price_updated_by_role": "OWNER",
                },
            )
            if created:
                created_count += 1
        self.stdout.write(self.style.SUCCESS(f"Seeded {created_count} items for {store.store_code}."))