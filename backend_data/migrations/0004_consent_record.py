import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('backend_data', '0003_diary_status_state_machine'),
    ]

    operations = [
        migrations.CreateModel(
            name='ConsentRecord',
            fields=[
                ('created_at', models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('id', models.CharField(max_length=64, primary_key=True, serialize=False)),
                ('user_role', models.CharField(max_length=16)),
                ('user_key', models.CharField(db_index=True, max_length=150)),
                ('user_full_name', models.CharField(blank=True, default='', max_length=255)),
                (
                    'kind',
                    models.CharField(
                        choices=[
                            ('KVKK', 'KVKK Aydınlatma Onayı'),
                            ('OPEN_CONSENT', 'Açık Rıza Beyanı'),
                        ],
                        max_length=32,
                    ),
                ),
                ('consent_version', models.CharField(default='v1', max_length=32)),
                ('given_at', models.DateTimeField()),
                ('revoked_at', models.DateTimeField(blank=True, null=True)),
                ('ip_address', models.GenericIPAddressField(blank=True, null=True)),
                ('user_agent', models.CharField(blank=True, default='', max_length=1024)),
                (
                    'source',
                    models.CharField(
                        choices=[
                            ('login', 'Giriş'),
                            ('register', 'Kayıt'),
                        ],
                        default='login',
                        max_length=32,
                    ),
                ),
            ],
            options={
                'ordering': ['-given_at'],
            },
        ),
        migrations.AddIndex(
            model_name='consentrecord',
            index=models.Index(fields=['user_role', 'user_key', 'kind'], name='consent_user_kind_idx'),
        ),
        migrations.AddIndex(
            model_name='consentrecord',
            index=models.Index(fields=['given_at'], name='consent_given_at_idx'),
        ),
    ]
