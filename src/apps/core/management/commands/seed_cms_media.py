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

        # 2. Section 1 (Who We Are): painted entrance gate, reed pavilion & trees photo (no people)
        sec_who = PageSection.objects.filter(page=about, section_key="who-we-are").first()
        if sec_who:
            sec_changed = False
            who_src = source_dir / "WhatsApp Image 2026-12-25 at 4.00.00 AM (1).jpeg"
            if not sec_who.image and who_src.is_file():
                content = optimize_image_to_webp(
                    who_src, max_edge=1200, quality=82, output_stem="about-who-entrance"
                )
                sec_who.image.save(content.name, content, save=False)
                sec_who.image_alt_en = (
                    "Painted Layla Farm entrance gate, shaded reed pavilion, and green trees in Nuweiba"
                )
                sec_who.image_alt_ar = (
                    "بوابة مزرعة ليلى المرسومة والمظلة الخشبية والأشجار الخضراء في نويبع"
                )
                sec_who.has_placeholder = False
                sec_changed = True
                updated += 1
            else:
                if sec_who.image and sec_who.has_placeholder:
                    sec_who.has_placeholder = False
                    sec_changed = True
                skipped += 1

            # If courtyard photo was previously attached here as secondary_image before Mission existed,
            # avoid duplicating the exact same courtyard image twice on the About page.
            if sec_who.secondary_image and "about-who-courtyard" in sec_who.secondary_image.name:
                sec_who.secondary_image.delete(save=False)
                sec_who.secondary_image = None
                sec_who.secondary_image_alt_en = ""
                sec_who.secondary_image_alt_ar = ""
                sec_changed = True

            if sec_changed:
                sec_who.save()

        # 2b. Homepage Section 3: Farm Camp for Volunteers (2 curated dusk/campfire photos)
        home_page = CmsPage.objects.filter(slug="home").first()
        if home_page:
            sec_camp = PageSection.objects.filter(page=home_page, section_key="farm-camp-volunteers").first()
            if sec_camp:
                camp_changed = False
                camp_lodge_src = source_dir / "WhatsApp Image 2026-12-25 at 4.00.01 AM.jpeg"
                camp_fire_src = source_dir / "WhatsApp Image 2026-12-25 at 4.00.00 AM.jpeg"

                if not sec_camp.image and camp_lodge_src.is_file():
                    content = optimize_image_to_webp(
                        camp_lodge_src,
                        max_edge=1200,
                        quality=82,
                        output_stem="home-camp-lodge",
                    )
                    sec_camp.image.save(content.name, content, save=False)
                    sec_camp.image_alt_en = "Desert lodge, stone-ringed palms, and garden lawn at twilight at Layla Farm camp in Nuweiba"
                    sec_camp.image_alt_ar = "مسكن المزرعة والنخيل والحديقة وقت الغروب في معسكر المتطوعين بمزرعة ليلى بنويبع"
                    camp_changed = True
                    updated += 1
                elif not sec_camp.image:
                    skipped += 1

                if not sec_camp.secondary_image and camp_fire_src.is_file():
                    content = optimize_image_to_webp(
                        camp_fire_src,
                        max_edge=1200,
                        quality=82,
                        output_stem="home-camp-fire",
                    )
                    sec_camp.secondary_image.save(content.name, content, save=False)
                    sec_camp.secondary_image_alt_en = "Warm evening campfire and tea kettle inside the reed volunteer shelter at Layla Farm"
                    sec_camp.secondary_image_alt_ar = "نار المخيم المسائية وإبريق الشاي داخل العريشة في معسكر المتطوعين بمزرعة ليلى"
                    camp_changed = True
                    updated += 1
                elif not sec_camp.secondary_image:
                    skipped += 1

                if sec_camp.image and sec_camp.secondary_image and sec_camp.has_placeholder:
                    sec_camp.has_placeholder = False
                    camp_changed = True

                if camp_changed:
                    sec_camp.save()

        # 3. Section 3 (Our Mission): 3 curated story photos stored as editable SectionItems
        # Note: 3.59.39 AM (3) shows an identifiable woman & children; 3.59.46 AM (2) shows evening visitors.
        # Kept strictly in gitignored MEDIA_ROOT pending client consent before production launch.
        sec_mission = PageSection.objects.filter(page=about, section_key="our-mission").first()
        if sec_mission:
            if sec_mission.image and "about-mission-courtyard" in sec_mission.image.name:
                sec_mission.image.delete(save=False)
                sec_mission.image = None
                sec_mission.image_alt_en = ""
                sec_mission.image_alt_ar = ""
                sec_mission.has_placeholder = False
                sec_mission.save()

            mission_specs = [
                (
                    "WhatsApp Image 2026-12-25 at 3.59.39 AM (3).jpeg",
                    "about-mission-harvest-community",
                    "Community Harvest in Greenhouse",
                    "حصاد المزرعة ومشاركة المجتمع",
                    "Organic cucumber harvest inside the greenhouse with local community members at Layla Farm",
                    "حصاد الخيار العضوي داخل الصوبة الزراعية بمشاركة المجتمع المحلي في مزرعة ليلى",
                    1,
                ),
                (
                    "WhatsApp Image 2026-12-25 at 3.59.46 AM (2).jpeg",
                    "about-mission-gathering",
                    "Evening Community Gathering",
                    "لقاءات التعلم والمشاركة",
                    "Evening community circle inside the shaded reed pergola at Layla Farm in Nuweiba",
                    "جلسة مسائية للتعلم والتفاعل المجتمعي داخل العريشة في مزرعة ليلى بنويبع",
                    2,
                ),
                (
                    "WhatsApp Image 2026-12-25 at 3.59.50 AM (2).jpeg",
                    "about-mission-night-garden",
                    "Cultivated Palms & Garden Beds",
                    "حديقة المزرعة والنخيل",
                    "Cultivated garden beds, young date palms, and nursery greenery at Layla Farm",
                    "أحواض الزراعة الخضراء والنخيل والشجيرات في مزرعة ليلى بنويبع",
                    3,
                ),
            ]
            for src_name, stem, t_en, t_ar, alt_en, alt_ar, order in mission_specs:
                m_src = source_dir / src_name
                item = (
                    SectionItem.objects.filter(section=sec_mission, title_en=t_en).first()
                    or SectionItem.objects.filter(section=sec_mission, display_order=order).first()
                )
                if not item and m_src.is_file():
                    item = SectionItem.objects.create(
                        section=sec_mission,
                        title_en=t_en,
                        title_ar=t_ar,
                        image_alt_en=alt_en,
                        image_alt_ar=alt_ar,
                        icon_class="bi-flower3",
                        display_order=order,
                        is_published=True,
                        has_placeholder=False,
                    )
                if item and not item.image and m_src.is_file():
                    content = optimize_image_to_webp(
                        m_src, max_edge=1200, quality=82, output_stem=stem
                    )
                    item.image.save(content.name, content, save=False)
                    item.image_alt_en = item.image_alt_en or alt_en
                    item.image_alt_ar = item.image_alt_ar or alt_ar
                    item.has_placeholder = False
                    item.save()
                    updated += 1
                else:
                    skipped += 1

            if sec_mission.has_placeholder and sec_mission.items.filter(is_published=True).exclude(image="").exists():
                sec_mission.has_placeholder = False
                sec_mission.save(update_fields=["has_placeholder", "updated_at"])

        # 4. Section 4 (Activities / Farming & R&D): attach the 6 pillar photos cleanly
        # Note: 3.59.43 AM.jpeg shows identifiable children & visitors; 3.59.58 AM (1).jpeg is a TikTok rainbow capture.
        # Kept strictly in gitignored MEDIA_ROOT pending client consent before production launch.
        sec_act = PageSection.objects.filter(page=about, section_key="farming-and-rd").first()
        if sec_act:
            activity_specs = [
                (
                    "Sustainable Agriculture",
                    "WhatsApp Image 2026-12-16 at 8.14.37 PM (2).jpeg",
                    "about-act-sustainable",
                    False,
                    "Freshly harvested organic parsley and heirloom tomatoes at Layla Farm in Nuweiba",
                    "حصاد طازج من الخضروات والورقيات والطماطم العضوية في مزرعة ليلى بنويبع",
                ),
                (
                    "Medicinal & Aromatic Plants",
                    "WhatsApp Image 2026-12-16 at 8.14.40 PM (1).jpeg",
                    "about-herbs-lemongrass",
                    False,
                    "Lemongrass and desert medicinal herbs along shaded garden beds at Layla Farm",
                    "نباتات حشيشة الليمون والأعشاب الطبية والعطرية في مزرعة ليلى بنويبع",
                ),
                (
                    "Superfoods & Specialty Crops",
                    "WhatsApp Image 2026-12-25 at 3.59.39 AM.jpeg",
                    "about-act-superfoods",
                    False,
                    "Heirloom red, yellow, orange, and green cherry tomatoes harvested at Layla Farm",
                    "تشكيلة من الطماطم الملونة والمحاصيل المميزة من إنتاج مزرعة ليلى بنويبع",
                ),
                (
                    "Beekeeping & Biodiversity",
                    "WhatsApp Image 2026-12-25 at 4.00.02 AM (1).jpeg",
                    "about-act-beekeeping",
                    False,
                    "Timber bee and farm cabins beside green trees and greenhouse at Layla Farm",
                    "أكواخ خشبية وسط الأشجار الخضراء والصوبة الزراعية في مزرعة ليلى بنويبع",
                ),
                (
                    "Research & Development",
                    "WhatsApp Image 2026-12-25 at 3.59.58 AM (1).jpeg",
                    "about-act-research",
                    True,
                    "Double rainbow above flowering desert flora, palms, and trial beds at Layla Farm",
                    "قوس قزح مزدوج فوق النباتات المزهرة والنخيل وأحواض التجارب في مزرعة ليلى",
                ),
                (
                    "Community Development",
                    "WhatsApp Image 2026-12-25 at 3.59.43 AM.jpeg",
                    "about-act-community",
                    True,
                    "Visitors, families, and local community gathered for an evening farm activity in Nuweiba",
                    "تجمع الزوار والعائلات والمجتمع المحلي في نشاط مسائي بمزرعة ليلى بنويبع",
                ),
            ]
            for title_en, src_name, stem, trim_bars, alt_en, alt_ar in activity_specs:
                act_item = SectionItem.objects.filter(section=sec_act, title_en=title_en).first()
                act_src = source_dir / src_name
                if act_item:
                    if not act_item.image and act_src.is_file():
                        content = optimize_image_to_webp(
                            act_src,
                            max_edge=1200,
                            quality=82,
                            output_stem=stem,
                            trim_black_bars=trim_bars,
                        )
                        act_item.image.save(content.name, content, save=False)
                        act_item.image_alt_en = alt_en
                        act_item.image_alt_ar = alt_ar
                        act_item.has_placeholder = False
                        act_item.save()
                        updated += 1
                    else:
                        if not act_item.image and not act_item.has_placeholder:
                            act_item.has_placeholder = True
                            if not act_item.image_alt_en:
                                act_item.image_alt_en = f"[Placeholder] Upload a real photo for {act_item.title_en}"
                            if not act_item.image_alt_ar:
                                act_item.image_alt_ar = f"[محتوى مؤقت] يُرجى رفع صورة حقيقية لقسم {act_item.title_ar}"
                            act_item.save(update_fields=["has_placeholder", "image_alt_en", "image_alt_ar", "updated_at"])
                        skipped += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"seed_cms_media finished cleanly (attached={updated}, skipped={skipped})."
            )
        )
