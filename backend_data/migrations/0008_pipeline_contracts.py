from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('backend_data', '0007_finalize_user_auth'),
    ]

    operations = [
        migrations.AddField(
            model_name='analysisresult',
            name='intensity',
            field=models.CharField(
                choices=[('LOW', 'Düşük'), ('MEDIUM', 'Orta'), ('HIGH', 'Yüksek')],
                default='LOW',
                max_length=16,
            ),
        ),
        migrations.AlterField(
            model_name='diaryentry',
            name='status',
            field=models.CharField(
                choices=[
                    ('PENDING', 'Beklemede'),
                    ('PROCESSING', 'İşleniyor'),
                    ('COMPLETED', 'Tamamlandı'),
                    ('ERROR', 'Hatalı'),
                ],
                default='PENDING',
                max_length=32,
            ),
        ),
        migrations.AlterField(
            model_name='analysisresult',
            name='risk_level',
            field=models.CharField(
                choices=[('NONE', 'Yok'), ('LOW', 'Düşük'), ('MEDIUM', 'Orta'), ('HIGH', 'Yüksek')],
                default='LOW',
                max_length=16,
            ),
        ),
        migrations.AlterField(
            model_name='notification',
            name='type',
            field=models.CharField(
                choices=[('RISK_ALERT', 'Risk uyarısı'), ('SYSTEM_INFO', 'Sistem bilgisi')],
                default='SYSTEM_INFO',
                max_length=32,
            ),
        ),
        migrations.AlterField(
            model_name='notification',
            name='channel',
            field=models.CharField(
                choices=[('IN_APP', 'Uygulama içi'), ('EMAIL', 'E-posta'), ('WEB_PUSH', 'Web push')],
                default='IN_APP',
                max_length=32,
            ),
        ),
        migrations.AlterField(
            model_name='notification',
            name='status',
            field=models.CharField(
                choices=[
                    ('PENDING', 'Beklemede'),
                    ('SENT', 'Gönderildi'),
                    ('FAILED', 'Başarısız'),
                    ('READ', 'Okundu'),
                ],
                default='PENDING',
                max_length=32,
            ),
        ),
    ]
