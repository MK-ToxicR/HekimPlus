"""P0-4: User.email artık UNIQUE.

Sırasıyla:
  1) Field'a null=True izni ver — '' satırlarını NULL'a çevirebilmek için.
  2) Mevcut '' satırlarını NULL'a normalize et.
     PostgreSQL ve SQLite çoklu NULL'a izin verir; çoklu '' UNIQUE ihlali olurdu.
  3) UNIQUE constraint'i ekle.

Reverse path '' restore ederken UNIQUE düşürülmüş olur; veri kaybı yok.
"""
from django.db import migrations, models


def normalize_empty_emails(apps, schema_editor):
    User = apps.get_model('backend_data', 'User')
    # Boş string olan email'leri NULL'a çekiyoruz — bu sayede tek bir
    # UNIQUE constraint birden fazla "email belirtmemiş" kullanıcıyı tolere eder.
    User.objects.filter(email='').update(email=None)


def restore_empty_emails(apps, schema_editor):
    User = apps.get_model('backend_data', 'User')
    # Geri alırken NULL → '' (önceki şema blank=True default='').
    User.objects.filter(email__isnull=True).update(email='')


class Migration(migrations.Migration):
    dependencies = [
        ('backend_data', '0009_alter_user_managers_alter_user_groups_and_more'),
    ]

    operations = [
        # Adım 1: null=True ekle. UNIQUE henüz yok — '' satırları sorun çıkarmaz.
        migrations.AlterField(
            model_name='user',
            name='email',
            field=models.EmailField(blank=True, max_length=254, null=True),
        ),
        # Adım 2: '' → NULL normalize. Idempotent — tekrar çalıştırılırsa hiç satır kalmadığı için no-op.
        migrations.RunPython(normalize_empty_emails, reverse_code=restore_empty_emails),
        # Adım 3: UNIQUE constraint. Bu noktada artık iki kullanıcı aynı '' email'e sahip değil.
        migrations.AlterField(
            model_name='user',
            name='email',
            field=models.EmailField(blank=True, max_length=254, null=True, unique=True),
        ),
    ]
