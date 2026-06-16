from django.apps import AppConfig


class BackendDataConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "backend_data"

    def ready(self):
        # P1-5 — KVKK mutasyon trail. django-auditlog'a izlenecek modelleri
        # burada kayıt et; signal'lar `apps.ready` aşamasında bağlanır. Paket
        # yüklü değilse sessizce geç (requirements.txt'te tanımlı, dev makinede
        # geçici eksiklik olabilir).
        try:
            from auditlog.registry import auditlog
            from .models import (
                AnalysisResult,
                DiaryEntry,
                Notification,
                Patient,
                PatientSchedule,
            )

            for model in (Patient, DiaryEntry, AnalysisResult, Notification, PatientSchedule):
                # include_fields=None → tüm alanlar; exclude_fields ile transcript
                # gibi büyük metinleri dışarıda bırakabiliriz ama mevcut alanlar
                # zaten KVKK kapsamında; trail için bütünlük öncelikli.
                auditlog.register(model)
        except ImportError:
            return None
        return None
