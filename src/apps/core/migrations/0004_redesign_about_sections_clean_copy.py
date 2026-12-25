from django.db import migrations


def upgrade_about_cms_sections(apps, schema_editor):
    """
    Safely migrate unmodified default About CMS sections to the redesigned structure:
    - Remove document numbering and duplicated eyebrows where still at old defaults.
    - Split combined `vision-and-mission` into separate editable `our-vision` and `our-mission`.
    - Convert `our-values` into `values_rows` with clean primary Arabic phrase & secondary English name.
    Safe and idempotent on both fresh DBs (already seeded cleanly by 0002) and existing DBs.
    """
    CmsPage = apps.get_model("core", "CmsPage")
    PageSection = apps.get_model("core", "PageSection")

    about = CmsPage.objects.filter(slug="about").first()
    if not about:
        return

    # 1. Clean numbered/duplicated eyebrows on existing sections only when unmodified
    sec_who = PageSection.objects.filter(page=about, section_key="who-we-are").first()
    if sec_who:
        changed = False
        if sec_who.eyebrow_en == "01 · Who We Are":
            sec_who.eyebrow_en = ""
            changed = True
        if sec_who.eyebrow_ar == "أولًا: من نحن؟":
            sec_who.eyebrow_ar = ""
            changed = True
        if changed:
            sec_who.save(update_fields=["eyebrow_en", "eyebrow_ar", "updated_at"])

    # 2. Split combined `vision-and-mission` into dedicated `our-vision` & `our-mission`
    sec_vm = PageSection.objects.filter(page=about, section_key="vision-and-mission").first()
    if sec_vm and not PageSection.objects.filter(page=about, section_key="our-vision").exists():
        items = list(sec_vm.items.order_by("display_order", "id"))
        vision_item = next((i for i in items if i.title_en == "Our Vision"), items[0] if len(items) >= 1 else None)
        mission_item = next((i for i in items if i.title_en == "Our Mission"), items[1] if len(items) >= 2 else None)

        if vision_item:
            PageSection.objects.create(
                page=about,
                section_key="our-vision",
                layout_type="vision_band",
                eyebrow_en="",
                eyebrow_ar="",
                heading_en=vision_item.title_en or "Our Vision",
                heading_ar=vision_item.title_ar or "رؤيتنا",
                body_en=vision_item.body_en,
                body_ar=vision_item.body_ar,
                display_order=2,
                is_published=sec_vm.is_published and vision_item.is_published,
                has_placeholder=vision_item.has_placeholder,
            )

        if mission_item and not PageSection.objects.filter(page=about, section_key="our-mission").exists():
            PageSection.objects.create(
                page=about,
                section_key="our-mission",
                layout_type="mission_split",
                eyebrow_en="",
                eyebrow_ar="",
                heading_en=mission_item.title_en or "Our Mission",
                heading_ar=mission_item.title_ar or "رسالتنا",
                body_en=mission_item.body_en,
                body_ar=mission_item.body_ar,
                image_alt_en="[Placeholder] Upload mission farm photo",
                image_alt_ar="[محتوى مؤقت] يُرجى رفع صورة لقسم رسالتنا",
                display_order=3,
                is_published=sec_vm.is_published and mission_item.is_published,
                has_placeholder=True,
            )

        sec_vm.delete()

    # 3. Clean `our-values` section & items (remove 1-8 numbers and duplicate eyebrow)
    sec_values = PageSection.objects.filter(page=about, section_key="our-values").first()
    if sec_values:
        changed = False
        if sec_values.layout_type == "pillar_cards":
            sec_values.layout_type = "values_rows"
            changed = True
        if sec_values.eyebrow_en == "03 · Core Principles":
            sec_values.eyebrow_en = ""
            changed = True
        if sec_values.eyebrow_ar == "رابعًا: قيمنا":
            sec_values.eyebrow_ar = ""
            changed = True
        if sec_values.display_order == 3:
            sec_values.display_order = 4
            changed = True
        if changed:
            sec_values.save()

        for item in sec_values.items.all():
            item_changed = False
            if item.badge_en in {f"0{n}" for n in range(1, 10)}:
                item.badge_en = ""
                item_changed = True
            if item.badge_ar in {str(n) for n in range(1, 10)}:
                item.badge_ar = ""
                item_changed = True
            prefix = f"{item.title_en} – "
            if item.title_ar.startswith(prefix):
                item.title_ar = item.title_ar[len(prefix):].strip()
                if not item.subtitle_ar:
                    item.subtitle_ar = item.title_en
                item_changed = True
            if item_changed:
                item.save()

    # 4. Clean `farming-and-rd` eyebrow & order
    sec_act = PageSection.objects.filter(page=about, section_key="farming-and-rd").first()
    if sec_act:
        changed = False
        if sec_act.eyebrow_en == "04 · Farming & Research":
            sec_act.eyebrow_en = ""
            changed = True
        if sec_act.eyebrow_ar == "خامسًا: مجالات عمل المزرعة":
            sec_act.eyebrow_ar = ""
            changed = True
        if sec_act.display_order == 4:
            sec_act.display_order = 5
            changed = True
        if changed:
            sec_act.save()

    # 5. Update `about-cta` order if unchanged
    sec_cta = PageSection.objects.filter(page=about, section_key="about-cta").first()
    if sec_cta and sec_cta.display_order == 5:
        sec_cta.display_order = 6
        sec_cta.save(update_fields=["display_order", "updated_at"])


def reverse_noop(apps, schema_editor):
    """Preserve CMS content without destructive rollback."""
    return None


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0003_alter_pagesection_layout_type"),
    ]

    operations = [
        migrations.RunPython(upgrade_about_cms_sections, reverse_code=reverse_noop),
    ]
