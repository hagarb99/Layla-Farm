from decimal import Decimal

from django.core.management.base import BaseCommand

from apps.catalog.models import Category, MeasurementUnit, Product


class Command(BaseCommand):
    help = "Seed editable sample categories, measurement units, and organic products for Layla Farm."

    def handle(self, *args, **options):
        units_data = [
            {"name_en": "Kilogram", "name_ar": "كيلوجرام", "symbol_en": "kg", "symbol_ar": "كجم"},
            {"name_en": "Bunch", "name_ar": "حزمة", "symbol_en": "bunch", "symbol_ar": "حزمة"},
            {"name_en": "Jar", "name_ar": "برطمان", "symbol_en": "jar", "symbol_ar": "برطمان"},
            {"name_en": "Box", "name_ar": "صندوق", "symbol_en": "box", "symbol_ar": "صندوق"},
        ]
        units = {}
        for item in units_data:
            unit, _ = MeasurementUnit.objects.get_or_create(
                name_en=item["name_en"],
                defaults=item,
            )
            units[item["symbol_en"]] = unit

        categories_data = [
            {"name_en": "Leafy Greens", "name_ar": "خضروات ورقية", "slug": "leafy-greens", "display_order": 1},
            {"name_en": "Medicinal & Aromatic Herbs", "name_ar": "نباتات طبية وعطرية", "slug": "herbs", "display_order": 2},
            {"name_en": "Organic Produce", "name_ar": "محاصيل عضوية", "slug": "organic-produce", "display_order": 3},
            {"name_en": "Farm Pantry", "name_ar": "منتجات المزرعة", "slug": "farm-pantry", "display_order": 4},
        ]
        categories = {}
        for item in categories_data:
            cat, _ = Category.objects.get_or_create(
                slug=item["slug"],
                defaults=item,
            )
            categories[item["slug"]] = cat

        products_data = [
            {
                "slug": "organic-kale",
                "sku": "LF-GRN-001",
                "category": categories["leafy-greens"],
                "unit": units["bunch"],
                "name_en": "Organic Curly Kale",
                "name_ar": "كيل عضوي طازج",
                "description_en": "Freshly harvested organic kale grown in Nuweiba mineral-rich soil.",
                "description_ar": "أوراق كيل عضوية طازجة مزروعة في تربة نويبع الغنية.",
                "price": Decimal("45.00"),
                "stock_quantity": 30,
            },
            {
                "slug": "new-zealand-spinach",
                "sku": "LF-GRN-002",
                "category": categories["leafy-greens"],
                "unit": units["kg"],
                "name_en": "New Zealand Spinach",
                "name_ar": "سبانخ نيوزيلندي عضوية",
                "description_en": "Crisp heat-tolerant organic spinach ideal for salads and warm dishes.",
                "description_ar": "سبانخ عضوية طازجة مثالية للسلطات والطهي.",
                "price": Decimal("70.00"),
                "stock_quantity": 20,
            },
            {
                "slug": "fresh-sinai-mint",
                "sku": "LF-HRB-001",
                "category": categories["herbs"],
                "unit": units["bunch"],
                "name_en": "Fresh Sinai Mint",
                "name_ar": "نعناع سيناوي طازج",
                "description_en": "Aromatic desert mint cultivated without synthetic pesticides.",
                "description_ar": "نعناع سيناوي عطري مزروع بدون مبيدات كيميائية.",
                "price": Decimal("20.00"),
                "stock_quantity": 50,
            },
            {
                "slug": "organic-dill-parsley-bundle",
                "sku": "LF-HRB-002",
                "category": categories["herbs"],
                "unit": units["bunch"],
                "name_en": "Organic Parsley & Dill",
                "name_ar": "بقدونس وشبت عضوي",
                "description_en": "Hand-picked kitchen herbs harvested every morning at Layla Farm.",
                "description_ar": "أعشاب مطبخ عضوية مقطوفة يدويًا كل صباح من مزرعة ليلى.",
                "price": Decimal("25.00"),
                "stock_quantity": 40,
            },
            {
                "slug": "sinai-cherry-tomatoes",
                "sku": "LF-PRD-001",
                "category": categories["organic-produce"],
                "unit": units["kg"],
                "name_en": "Sun-Ripened Cherry Tomatoes",
                "name_ar": "طماطم شيري عضوية",
                "description_en": "Sweet organic cherry tomatoes ripened under the South Sinai sun.",
                "description_ar": "طماطم شيري عضوية حلوة المذاق ناضجة تحت شمس جنوب سيناء.",
                "price": Decimal("85.00"),
                "stock_quantity": 18,
            },
            {
                "slug": "sinai-harvest-box",
                "sku": "LF-PNT-001",
                "category": categories["farm-pantry"],
                "unit": units["box"],
                "name_en": "Weekly Sinai Harvest Box",
                "name_ar": "صندوق خيرات سيناء الأسبوعي",
                "description_en": "Curated seasonal mix of organic leafy greens, herbs, and farm produce.",
                "description_ar": "تشكيلة موسمية مختارة من الورقيات والأعشاب والمحاصيل العضوية.",
                "price": Decimal("260.00"),
                "stock_quantity": 12,
            },
        ]

        created_count = 0
        for item in products_data:
            _, created = Product.objects.get_or_create(
                slug=item["slug"],
                defaults=item,
            )
            if created:
                created_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Sample data ready ({created_count} new products created; existing records preserved)."
            )
        )
