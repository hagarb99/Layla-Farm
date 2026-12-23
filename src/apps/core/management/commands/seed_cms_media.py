"""Idempotent, non-overwriting management command to import real Farm Data photos into MEDIA_ROOT."""

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.core.models import CmsPage, PageSection, SectionItem
from apps.core.validators import optimize_image_to_webp

PLACEHOLDER_ACTIVITY_TITLES = {
    "Sustainable Agriculture",
    "Superfoods & Specialty Crops",
    "Beekeeping & Biodiversity",
    "Research & Development",
    "Community Development",
}


class Command(BaseCommand):
    help = (
        "Resize, compress to WebP, and attach approved Layla Farm photos from Farm Data/ "
        "into MEDIA_ROOT without overwriting any existing dashboard uploads."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--source-dir",
            default=str(Path(settings.BASE_DIR).parent / "Farm Data"),
            help="Directory containing local client photos (defaults to <repo>/Farm Data).",
        )

    def handle(self, *args, **options):
        source_dir = Path(options["source_dir"])
        if not source_dir.exists():
            self.stdout.write(self.style.WARNING(f"Source directory not found, skipping cleanly: {source_dir}"))
            return

        about = CmsPage.objects.filter(slug="about").first()
        if not about:
            self.stdout.write(self.style.WARNING("About CmsPage not found; run migrations first."))
            return

        updated = 0
        skipped = 0

        # 1. About Hero image (16:9 shade greenhouse; no people)
        hero_src = source_dir / "WhatsApp Image 2026-12-16 at 8.14.37 PM (1).jpeg"
        if not about.hero_image and hero_src.is_file():
            content = optimize_image_to_webp(
                hero_src, max_edge=1600, quality=82, output_stem="about-hero-greenhouse"
            )
            about.hero_image.save(content.name, content, save=False)
            about.hero_image_alt_en = (
                "Organic shade greenhouse beds with leafy greens, amaranth, and herbs at Layla Farm in Nuweiba"
            )
            about.hero_image_alt_ar = (
                "أحواض الزراعة العضوية داخل الصوبة الزراعية في مزرعة ليلى بنويبع"
            )
            about.has_placeholder = False
            about.save()
            updated += 1
        else:
            skipped += 1

        # 2. Section 1 (Who We Are): primary harvest photo + secondary stone courtyard photo (no people)
        sec_who = PageSection.objects.filter(page=about, section_key="who-we-are").first()
        if sec_who:
            sec_changed = False
            harvest_src = source_dir / "WhatsApp Image 2026-12-16 at 8.14.37 PM (2).jpeg"
            if not sec_who.image and harvest_src.is_file():
                content = optimize_image_to_webp(
                    harvest_src, max_edge=1200, quality=82, output_stem="about-who-harvest"
                )
                sec_who.image.save(content.name, content, save=False)
                sec_who.image_alt_en = (
                    "Freshly harvested organic parsley and cherry tomatoes in a basin at Layla Farm"
                )
                sec_who.image_alt_ar = (
                    "حصاد طازج من البقدونس والطماطم العضوية في مزرعة ليلى بنويبع"
                )
                sec_changed = True
                updated += 1
            else:
                skipped += 1

            courtyard_src = source_dir / "WhatsApp Image 2026-12-16 at 8.14.40 PM.jpeg"
            if not sec_who.secondary_image and courtyard_src.is_file():
                content = optimize_image_to_webp(
                    courtyard_src, max_edge=1200, quality=82, output_stem="about-who-courtyard"
                )
                sec_who.secondary_image.save(content.name, content, save=False)
                sec_who.secondary_image_alt_en = (
                    "Stone lodge, young palms, and desert farm courtyard at Layla Farm in Nuweiba"
                )
                sec_who.secondary_image_alt_ar = (
                    "المبنى الحجري وساحة النخيل والشجيرات في مزرعة ليلى بنويبع"
                )
                sec_changed = True
                updated += 1
            else:
                skipped += 1

            if sec_changed:
                if sec_who.image and sec_who.secondary_image:
                    sec_who.has_placeholder = False
                sec_who.save()

        # 3. Section 4 (Activities): Lemongrass & aromatic herbs photo (no people)
        # Note: WhatsApp Image 2026-12-16 at 8.14.37 PM.jpeg (woman + visitors) stays EXCLUDED pending consent.
        sec_act = PageSection.objects.filter(page=about, section_key="farming-and-rd").first()
        if sec_act:
            herbs_item = SectionItem.objects.filter(
                section=sec_act, title_en="Medicinal & Aromatic Plants"
            ).first()
            herbs_src = source_dir / "WhatsApp Image 2026-12-16 at 8.14.40 PM (1).jpeg"
            if herbs_item:
                if not herbs_item.image and herbs_src.is_file():
                    content = optimize_image_to_webp(
                        herbs_src, max_edge=1200, quality=82, output_stem="about-herbs-lemongrass"
                    )
                    herbs_item.image.save(content.name, content, save=False)
                    herbs_item.image_alt_en = (
                        "Lemongrass and desert medicinal herbs along shaded garden beds at Layla Farm"
                    )
                    herbs_item.image_alt_ar = (
                        "نباتات حشيشة الليمون والأعشاب الطبية والعطرية في مزرعة ليلى بنويبع"
                    )
                    herbs_item.has_placeholder = False
                    herbs_item.save()
                    updated += 1
                else:
                    skipped += 1

            # Ensure the 5 activity cards without suitable photos are clearly flagged as placeholders
            for item in SectionItem.objects.filter(
                section=sec_act, title_en__in=PLACEHOLDER_ACTIVITY_TITLES
            ):
                if not item.image and not item.has_placeholder:
                    item.has_placeholder = True
                    if not item.image_alt_en:
                        item.image_alt_en = f"[Placeholder] Upload a real photo for {item.title_en}"
                    if not item.image_alt_ar:
                        item.image_alt_ar = f"[محتوى مؤقت] يُرجى رفع صورة حقيقية لقسم {item.title_ar}"
                    item.save(update_fields=["has_placeholder", "image_alt_en", "image_alt_ar", "updated_at"])

        self.stdout.write(
            self.style.SUCCESS(
                f"seed_cms_media finished cleanly (attached={updated}, skipped={skipped})."
            )
        )
