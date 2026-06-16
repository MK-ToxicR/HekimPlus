from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('backend_data', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='doctor',
            name='theme_preference',
            field=models.CharField(blank=True, default='main', max_length=50),
        ),
        migrations.AddField(
            model_name='patient',
            name='theme_preference',
            field=models.CharField(blank=True, default='main', max_length=50),
        ),
    ]
