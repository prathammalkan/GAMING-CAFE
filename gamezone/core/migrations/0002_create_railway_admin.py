from django.db import migrations


class Migration(migrations.Migration):
    """Historical migration kept as a no-op; never embed hardcoded credentials."""

    dependencies = [
        ("core", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(migrations.RunPython.noop, migrations.RunPython.noop),
    ]
