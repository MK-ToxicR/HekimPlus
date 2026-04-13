from django.db import models
from django.utils import timezone


class TimestampedModel(models.Model):
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Doctor(TimestampedModel):
    id = models.CharField(max_length=64, primary_key=True)
    username = models.CharField(max_length=150, unique=True, db_index=True)
    full_name = models.CharField(max_length=255, unique=True)
    password = models.CharField(max_length=255, blank=True, default='')
    clinic_code = models.CharField(max_length=64, blank=True, default='')
    title = models.CharField(max_length=128, blank=True, default='')
    specialty = models.CharField(max_length=255, blank=True, default='Psikolojik Danışmanlık')
    phone = models.CharField(max_length=32, blank=True, default='')
    theme_preference = models.CharField(max_length=50, blank=True, default='main')

    class Meta:
        ordering = ['full_name']

    def __str__(self) -> str:
        return self.full_name


class Patient(TimestampedModel):
    id = models.CharField(max_length=64, primary_key=True)
    doctor = models.ForeignKey(
        Doctor,
        related_name='patients',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
    )
    username = models.CharField(max_length=150, unique=True, db_index=True)
    full_name = models.CharField(max_length=255, db_index=True)
    password = models.CharField(max_length=255, blank=True, default='')
    phone = models.CharField(max_length=32, blank=True, default='')
    approved = models.BooleanField(default=False, db_index=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    theme_preference = models.CharField(max_length=50, blank=True, default='main')

    class Meta:
        ordering = ['full_name']
        constraints = [
            models.UniqueConstraint(
                fields=['doctor', 'full_name'],
                name='uq_patient_doctor_full_name',
            ),
        ]

    def __str__(self) -> str:
        return self.full_name


class DiaryEntry(TimestampedModel):
    id = models.CharField(max_length=64, primary_key=True)
    patient = models.ForeignKey(
        Patient,
        related_name='diary_entries',
        on_delete=models.CASCADE,
    )
    doctor = models.ForeignKey(
        Doctor,
        related_name='diary_entries',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    patient_key = models.CharField(max_length=150, db_index=True, blank=True, default='')
    patient_name = models.CharField(max_length=255, db_index=True, blank=True, default='')
    doctor_name = models.CharField(max_length=255, db_index=True, blank=True, default='')
    transcript_text = models.TextField(blank=True, default='')
    audio_uri = models.CharField(max_length=500, blank=True, default='')
    status = models.CharField(max_length=32, default='COMPLETED')
    review_status = models.CharField(max_length=32, default='UNREVIEWED')
    stress = models.PositiveSmallIntegerField(default=0)
    risk = models.CharField(max_length=32, blank=True, default='')
    badge = models.CharField(max_length=16, blank=True, default='')
    mood = models.CharField(max_length=64, blank=True, default='')
    mood_score = models.FloatField(default=0)
    sleep = models.CharField(max_length=64, blank=True, default='')
    ai_sentiment_label = models.CharField(max_length=64, blank=True, default='')
    ai_sentiment_confidence = models.FloatField(default=0)
    ai_provider = models.CharField(max_length=64, blank=True, default='')
    ai_model_id = models.CharField(max_length=255, blank=True, default='')
    ai_reply = models.TextField(blank=True, default='')
    ai_crisis_hint = models.BooleanField(default=False)
    ai_disclaimer = models.TextField(blank=True, default='')
    event_timestamp = models.BigIntegerField(default=0, db_index=True)

    class Meta:
        ordering = ['-event_timestamp', '-created_at']
        indexes = [
            models.Index(fields=['doctor_name', 'event_timestamp'], name='diary_doctor_ts_idx'),
            models.Index(fields=['patient_name', 'event_timestamp'], name='diary_patient_ts_idx'),
        ]

    def __str__(self) -> str:
        return f'{self.patient_name or self.patient.username} @ {self.event_timestamp}'


class AnalysisResult(TimestampedModel):
    id = models.CharField(max_length=64, primary_key=True)
    diary_entry = models.ForeignKey(
        DiaryEntry,
        related_name='analysis_results',
        on_delete=models.CASCADE,
    )
    analysis_kind = models.CharField(max_length=64, default='risk_v1')
    emotion_label = models.CharField(max_length=64, default='neutral')
    risk_level = models.CharField(max_length=16, default='LOW')
    risk_score = models.FloatField(default=0)
    key_phrases_payload = models.JSONField(default=dict, blank=True)
    source = models.CharField(max_length=64, default='backend_core')

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['diary_entry', 'analysis_kind'],
                name='uq_analysis_diary_kind',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.diary_entry_id}:{self.analysis_kind}'


class Notification(TimestampedModel):
    id = models.CharField(max_length=64, primary_key=True)
    doctor = models.ForeignKey(
        Doctor,
        related_name='notifications',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    patient = models.ForeignKey(
        Patient,
        related_name='notifications',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    diary_entry = models.ForeignKey(
        DiaryEntry,
        related_name='notifications',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    doctor_name = models.CharField(max_length=255, blank=True, default='')
    patient_name = models.CharField(max_length=255, blank=True, default='')
    type = models.CharField(max_length=32, default='SYSTEM_INFO')
    channel = models.CharField(max_length=32, default='IN_APP')
    status = models.CharField(max_length=32, default='SENT')
    title = models.CharField(max_length=255, default='Bildirim')
    text = models.TextField(blank=True, default='')
    sent_at = models.DateTimeField(null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['doctor_name', 'created_at'], name='notif_doctor_ts_idx'),
            models.Index(fields=['patient_name', 'created_at'], name='notif_patient_ts_idx'),
        ]

    def __str__(self) -> str:
        return self.title


class AIChatLog(TimestampedModel):
    id = models.CharField(max_length=64, primary_key=True)
    patient = models.ForeignKey(
        Patient,
        related_name='ai_chats',
        on_delete=models.CASCADE,
    )
    doctor = models.ForeignKey(
        Doctor,
        related_name='ai_chats',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    patient_key = models.CharField(max_length=150, db_index=True, blank=True, default='')
    patient_name = models.CharField(max_length=255, db_index=True, blank=True, default='')
    doctor_name = models.CharField(max_length=255, db_index=True, blank=True, default='')
    user_message = models.TextField(blank=True, default='')
    ai_reply = models.TextField(blank=True, default='')
    ai_sentiment_label = models.CharField(max_length=64, blank=True, default='')
    ai_sentiment_confidence = models.FloatField(default=0)
    ai_provider = models.CharField(max_length=64, blank=True, default='')
    ai_model_id = models.CharField(max_length=255, blank=True, default='')
    ai_crisis_hint = models.BooleanField(default=False)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['patient_name', 'created_at'], name='aichat_patient_ts_idx'),
        ]

    def __str__(self) -> str:
        return self.patient_name or self.patient.username
