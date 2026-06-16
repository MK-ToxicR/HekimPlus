"""P0-4: Patient.doctor zorunlu.

ER diyagramı: her danışan tek bir doktora bağlanır (NOT NULL).
Veri katmanı seviyesinde zorlandığı an, doctor=None ile yaratılmış
"yetim" satırlara yer kalmaz. Bu migration mevcut yetim danışanları
geçici bir "system.unassigned" doktoruna bağlayıp ardından NOT NULL'a
çevirir; veri kaybı yok.
"""
import django.db.models.deletion
from django.db import migrations, models


def assign_placeholder_doctor(apps, schema_editor):
    Patient = apps.get_model('backend_data', 'Patient')
    Doctor = apps.get_model('backend_data', 'Doctor')
    User = apps.get_model('backend_data', 'User')

    pending_qs = Patient.objects.filter(doctor__isnull=True)
    if not pending_qs.exists():
        # Yaygın durum: seed üzerinden tüm danışanlar zaten bir doktora bağlı.
        return

    # Yetim danışanlar için tek bir "Atama Bekleyen" doktoru üretiyoruz.
    # is_active=False login'i kapatır; password='!' unusable hash ile aynı semantiği taşır.
    placeholder_user, _ = User.objects.get_or_create(
        username='system.unassigned',
        defaults={
            'id': 'user_unassigned',
            'role': 'doctor',
            'is_active': False,
            'is_staff': False,
            'is_superuser': False,
            'password': '!',
            'email': None,
        },
    )
    doctor, _ = Doctor.objects.get_or_create(
        username='system.unassigned',
        defaults={
            'id': 'doctor_unassigned',
            'user': placeholder_user,
            'full_name': 'Atama Bekleyen',
            'clinic_code': 'SYS',
            'title': '',
            'specialty': 'Atama bekleyen kayıtlar',
            'phone': '',
        },
    )
    pending_qs.update(doctor=doctor)


def detach_placeholder_doctor(apps, schema_editor):
    # Geri alma: NOT NULL kalkıyor; placeholder doktora bağlı kayıtları boşa çıkarmıyoruz
    # — gerçek doktor ataması zaten manuel bir işti, otomatik geri çekmek yanlış olur.
    pass


class Migration(migrations.Migration):
    dependencies = [
        ('backend_data', '0010_user_email_unique'),
    ]

    operations = [
        # Önce veri tabakasını NOT NULL'a uygun hale getir,
        # sonra şemayı NOT NULL'a çevir.
        migrations.RunPython(assign_placeholder_doctor, reverse_code=detach_placeholder_doctor),
        migrations.AlterField(
            model_name='patient',
            name='doctor',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='patients',
                to='backend_data.doctor',
            ),
        ),
    ]
