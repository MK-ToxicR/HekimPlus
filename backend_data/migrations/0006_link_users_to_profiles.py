import django.db.models.deletion
from django.contrib.auth.hashers import make_password
from django.db import migrations, models

from backend_data.utils import stable_id


def link_existing_profiles(apps, schema_editor):
    """Mevcut Doctor/Patient kayıtlarını User'a bağla; plaintext parolayı Argon2'ye dönüştür.

    Tarihsel modeller (apps.get_model) AbstractBaseUser metodlarını içermez, bu
    yüzden `set_password` yerine `make_password` ile doğrudan hash basıyoruz.
    """
    User = apps.get_model('backend_data', 'User')
    Doctor = apps.get_model('backend_data', 'Doctor')
    Patient = apps.get_model('backend_data', 'Patient')

    for doctor in Doctor.objects.filter(user__isnull=True):
        username = (doctor.username or '').strip()
        if not username:
            continue
        plaintext = (doctor.password or '').strip()
        password_hash = make_password(plaintext) if plaintext else make_password(None)
        user, _ = User.objects.get_or_create(
            username=username,
            defaults={
                'id': stable_id('user', username),
                'role': 'doctor',
                'is_active': True,
                'is_staff': False,
                'is_superuser': False,
                'password': password_hash,
            },
        )
        # Aynı username daha önce yaratılmışsa parolasını yine güncelle
        if plaintext and user.password != password_hash:
            user.password = password_hash
            user.save(update_fields=['password'])
        doctor.user = user
        doctor.save(update_fields=['user', 'updated_at'])

    for patient in Patient.objects.filter(user__isnull=True):
        username = (patient.username or '').strip()
        if not username:
            continue
        plaintext = (patient.password or '').strip()
        password_hash = make_password(plaintext) if plaintext else make_password(None)
        user, _ = User.objects.get_or_create(
            username=username,
            defaults={
                'id': stable_id('user', username),
                'role': 'patient',
                'is_active': True,
                'is_staff': False,
                'is_superuser': False,
                'password': password_hash,
            },
        )
        if plaintext and user.password != password_hash:
            user.password = password_hash
            user.save(update_fields=['password'])
        patient.user = user
        patient.save(update_fields=['user', 'updated_at'])


def unlink_profiles(apps, schema_editor):
    """Reverse: profile.user'ları NULL'a çek ve oluşturulan User'ları sil."""
    User = apps.get_model('backend_data', 'User')
    Doctor = apps.get_model('backend_data', 'Doctor')
    Patient = apps.get_model('backend_data', 'Patient')
    Doctor.objects.update(user=None)
    Patient.objects.update(user=None)
    User.objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [
        ('backend_data', '0005_user_model'),
    ]

    operations = [
        migrations.AddField(
            model_name='doctor',
            name='user',
            field=models.OneToOneField(
                null=True,
                blank=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name='doctor_profile',
                to='backend_data.user',
            ),
        ),
        migrations.AddField(
            model_name='patient',
            name='user',
            field=models.OneToOneField(
                null=True,
                blank=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name='patient_profile',
                to='backend_data.user',
            ),
        ),
        migrations.RunPython(link_existing_profiles, reverse_code=unlink_profiles),
    ]
