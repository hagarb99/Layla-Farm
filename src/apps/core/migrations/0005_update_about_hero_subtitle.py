from django.db import migrations


OLD_SUBTITLE_EN = (
    "An agricultural, environmental, and educational space in the heart of Nuweiba, South Sinai."
)
OLD_SUBTITLE_AR = (
    "مساحة زراعية وبيئية وتعليمية في قلب طبيعة نويبع بجنوب سيناء."
)
NEW_SUBTITLE_EN = (
    "Layla Farm is an organic learning farm in Nuweiba. We grow vegetables, medicinal and aromatic plants, welcome volunteers, and support our local community."
)
NEW_SUBTITLE_AR = (
    "مزرعة ليلى مزرعة عضوية للتعلم في نويبع، بنزرع خضر ونباتات طبية وعطرية، ونستقبل المتطوعين، وندعم المجتمع المحلي."
)


def update_about_subtitle(apps, schema_editor):
    """Update About page hero subtitle if it is still at the previous seeded default."""
    CmsPage = apps.get_model("core", "CmsPage")
    about = CmsPage.objects.filter(slug="about").first()
    if not about:
        return
    changed = False
    if about.subtitle_en == OLD_SUBTITLE_EN:
        about.subtitle_en = NEW_SUBTITLE_EN
        changed = True
    if about.subtitle_ar == OLD_SUBTITLE_AR:
        about.subtitle_ar = NEW_SUBTITLE_AR
        changed = True
    if changed:
        about.save(update_fields=["subtitle_en", "subtitle_ar", "updated_at"])


def reverse_noop(apps, schema_editor):
    """Preserve CMS content without destructive rollback."""
    return None


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0004_redesign_about_sections_clean_copy"),
    ]

    operations = [
        migrations.RunPython(update_about_subtitle, reverse_code=reverse_noop),
    ]
