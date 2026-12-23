from django.db import migrations

from apps.core.cms_seed import seed_cms_defaults


def reverse_noop(apps, schema_editor):
    """Do not delete potentially edited CMS content on migration rollback."""
    return None


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_cms_defaults, reverse_code=reverse_noop),
    ]
