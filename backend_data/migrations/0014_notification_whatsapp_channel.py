# Generated manually for Hekim+ Twilio WhatsApp notification channel.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('backend_data', '0013_notification_sms_channel'),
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
                    ('WHATSAPP', 'WhatsApp'),
                ],
                default='IN_APP',
                max_length=32,
            ),
        ),
    ]
