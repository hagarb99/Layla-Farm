from django.db import migrations


def forwards_func(apps, schema_editor):
    from apps.core.cms_seed import seed_home_camp_defaults

    seed_home_camp_defaults(apps, schema_editor)


def backwards_func(apps, schema_editor):
    CmsPage = apps.get_model("core", "CmsPage")
    CmsPage.objects.filter(slug="home").delete()


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0005_update_about_hero_subtitle"),
    ]

    operations = [
        migrations.RunPython(forwards_func, backwards_func),
    ]
