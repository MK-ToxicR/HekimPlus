# Generated manually for Hekim+ Twilio SMS notification channel.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('backend_data', '0012_patient_schedule'),
    ]

    operations = [
        migrations.AlterField(
            model_name='notification',
            name='channel',
            field=models.CharField(
                choices=[
                    ('IN_APP', 'Uygulama içi'),
                    ('EMAIL', 'E-posta'),
                    ('WEB_PUSH', 'Web push'),
                    ('SMS', 'SMS'),
                ],
                default='IN_APP',
                max_length=32,
            ),
        ),
    ]
