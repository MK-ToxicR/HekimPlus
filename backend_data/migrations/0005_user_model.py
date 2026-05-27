from django.db import migrations


class Migration(migrations.Migration):
    """Compatibility migration.

    Custom User ilk migration'da olmalı; taze kurulum için model 0001'e taşındı.
    Bu dosya eski migration zincirindeki 0006 bağımlılığını bozmamak için no-op kalır.
    """

    dependencies = [
        ('backend_data', '0004_consent_record'),
    ]

    operations = []
