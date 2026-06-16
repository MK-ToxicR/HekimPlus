from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('backend_data', '0002_theme_preference'),
    ]

    operations = [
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
                default='COMPLETED',
                max_length=32,
            ),
        ),
        migrations.AddConstraint(
            model_name='diaryentry',
            constraint=models.CheckConstraint(
                check=models.Q(status__in=['PENDING', 'PROCESSING', 'COMPLETED', 'ERROR']),
                name='diary_status_valid',
            ),
        ),
    ]
