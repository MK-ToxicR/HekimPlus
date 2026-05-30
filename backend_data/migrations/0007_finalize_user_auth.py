from django.db import migrations, models


class Migration(migrations.Migration):
    """P0.1 finalize: profile.user artık zorunlu; Doctor/Patient.password kaldırılıyor.

    Bu migration `0006_link_users_to_profiles` çalışmadan önce uygulanırsa
    not-null kısıtı veri kaybına yol açabilir. Migration zinciri sıralıdır;
    yine de geri alma (reverse) yolunda password alanları geri eklenirse boş
    string default'u korunur.
    """

    dependencies = [
        ('backend_data', '0006_link_users_to_profiles'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='doctor',
            name='password',
        ),
        migrations.RemoveField(
            model_name='patient',
            name='password',
        ),
    ]
