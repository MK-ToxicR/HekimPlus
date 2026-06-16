from django.contrib.auth.models import (
    AbstractBaseUser,
    BaseUserManager,
    PermissionsMixin,
)
from django.db import models
from django.utils import timezone

from .utils import stable_id


class UserManager(BaseUserManager):
    """Hekim+ özelinde role-aware User manager.

    Parolaların plaintext saklanmasını engellemek için `set_password` her
    yeni kullanıcı oluşturma yolundan zorunlu olarak geçer. P0.1 ile gelen
    Argon2 hasher'ı `set_password` üzerinden uygulanır.
    """

    use_in_migrations = True

    def _create_user(self, username, password, role, **extra_fields):
        if not username:
            raise ValueError('username zorunludur')
        if not role:
            raise ValueError('role zorunludur')
        username = username.strip()
        user = self.model(
            id=extra_fields.pop('id', stable_id('user', username)),
            username=username,
            role=role,
            **extra_fields,
        )
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_user(self, username, password=None, role='patient', **extra_fields):
        extra_fields.setdefault('is_staff', False)
        extra_fields.setdefault('is_superuser', False)
        extra_fields.setdefault('is_active', True)
        return self._create_user(username, password, role, **extra_fields)

    def create_superuser(self, username, password, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)
        extra_fields.setdefault('role', User.ROLE_ADMIN)
        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser is_staff=True olmalı')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser is_superuser=True olmalı')
        role = extra_fields.pop('role')
        return self._create_user(username, password, role, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    """Hekim+ canonical auth kullanıcısı.

    Doctor ve Patient artık User'a OneToOneField ile bağlı profile modelleridir.
    RBAC için `role` alanı kullanılır; permission class'ları bu alana göre filtre uygular.
    Parolalar `PASSWORD_HASHERS[0]` (Argon2) ile hash'lenir.
    """

    ROLE_DOCTOR = 'doctor'
    ROLE_PATIENT = 'patient'
    ROLE_ADMIN = 'admin'
    ROLE_CHOICES = [
        (ROLE_DOCTOR, 'Hekim'),
        (ROLE_PATIENT, 'Danışan'),
        (ROLE_ADMIN, 'Yönetici'),
    ]

    id = models.CharField(max_length=64, primary_key=True)
    username = models.CharField(max_length=150, unique=True, db_index=True)
    # P0-4: ER diyagramı `email UNIQUE` der; null=True UNIQUE'in çoklu NULL'a
    # izin vermesi için zorunlu (mevcut placeholder seed kayıtlarında email
    # yoktu). blank=True korunur: register form email'i ister, login akışı
    # username üzerinden çalıştığı için boş bırakılabilir.
    email = models.EmailField(blank=True, null=True, unique=True)
    role = models.CharField(max_length=16, choices=ROLE_CHOICES, db_index=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = 'username'
    EMAIL_FIELD = 'email'
    REQUIRED_FIELDS = ['role']

    class Meta:
        ordering = ['username']
        indexes = [
            models.Index(fields=['role', 'is_active'], name='user_role_active_idx'),
        ]

    def __str__(self) -> str:
        return self.username


class TimestampedModel(models.Model):
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Doctor(TimestampedModel):
    id = models.CharField(max_length=64, primary_key=True)
    # P0.1: Canonical auth artık User üzerinde. `username` alanı geçici olarak
    # denormalize tutuluyor (P2'de view/queryset refactor sonrası kaldırılacak).
    # `password` alanı plaintext olduğu için P0.1 ile kaldırıldı; auth `user.check_password()`.
    user = models.OneToOneField(
        'User',
        on_delete=models.CASCADE,
        related_name='doctor_profile',
        null=True,
        blank=True,
    )
    username = models.CharField(max_length=150, unique=True, db_index=True)
    full_name = models.CharField(max_length=255, unique=True)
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
    # P0.1: Canonical auth artık User üzerinde. `username` denormalize geçici.
    user = models.OneToOneField(
        'User',
        on_delete=models.CASCADE,
        related_name='patient_profile',
        null=True,
        blank=True,
    )
    # P0-4 — ER diyagramı: her danışan tek doktora bağlanır. View katmanı zaten
    # bunu kuvvetlendiriyordu; artık DB seviyesinde de zorunlu. on_delete=PROTECT
    # ile doktor silinmek istenirse veri kaybı engellenir (KVKK silme akışı için
    # ayrı bir transfer/anonimleştirme adımı gerekir).
    doctor = models.ForeignKey(
        Doctor,
        related_name='patients',
        on_delete=models.PROTECT,
    )
    username = models.CharField(max_length=150, unique=True, db_index=True)
    full_name = models.CharField(max_length=255, db_index=True)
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
    # Pipeline state machine — rapor 2.2.1 ile uyumlu.
    # FR-3/FR-4/FR-5 hattında audio upload edildiğinde PENDING; STT/NLP başlayınca
    # PROCESSING; başarılı analiz sonrası COMPLETED; hata durumunda ERROR.
    STATUS_PENDING = 'PENDING'
    STATUS_PROCESSING = 'PROCESSING'
    STATUS_COMPLETED = 'COMPLETED'
    STATUS_ERROR = 'ERROR'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Beklemede'),
        (STATUS_PROCESSING, 'İşleniyor'),
        (STATUS_COMPLETED, 'Tamamlandı'),
        (STATUS_ERROR, 'Hatalı'),
    ]
    ALLOWED_STATUSES = frozenset(value for value, _ in STATUS_CHOICES)
    VALID_TRANSITIONS = {
        STATUS_PENDING: {STATUS_PROCESSING, STATUS_ERROR},
        STATUS_PROCESSING: {STATUS_COMPLETED, STATUS_ERROR},
        STATUS_COMPLETED: set(),
        STATUS_ERROR: {STATUS_PENDING},
    }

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
    status = models.CharField(
        max_length=32,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING,
    )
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
        constraints = [
            models.CheckConstraint(
                check=models.Q(status__in=['PENDING', 'PROCESSING', 'COMPLETED', 'ERROR']),
                name='diary_status_valid',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.patient_name or self.patient.username} @ {self.event_timestamp}'

    def transition_status(self, new_status: str, *, save: bool = True) -> None:
        """Status geçişini doğrulayıp uygular.

        Geçersiz hedef veya yasak geçiş için ValueError fırlatır.
        same-state çağrıları no-op'tur (idempotent — task retry'larında kullanışlı).
        """
        if new_status not in self.ALLOWED_STATUSES:
            raise ValueError(f"Unknown DiaryEntry status: {new_status!r}")
        if new_status == self.status:
            return
        allowed = self.VALID_TRANSITIONS.get(self.status, set())
        if new_status not in allowed:
            raise ValueError(
                f"Invalid DiaryEntry status transition: {self.status!r} -> {new_status!r}"
            )
        self.status = new_status
        if save:
            self.save(update_fields=['status', 'updated_at'])


class AnalysisResult(TimestampedModel):
    INTENSITY_LOW = 'LOW'
    INTENSITY_MEDIUM = 'MEDIUM'
    INTENSITY_HIGH = 'HIGH'
    INTENSITY_CHOICES = [
        (INTENSITY_LOW, 'Düşük'),
        (INTENSITY_MEDIUM, 'Orta'),
        (INTENSITY_HIGH, 'Yüksek'),
    ]

    RISK_NONE = 'NONE'
    RISK_LOW = 'LOW'
    RISK_MEDIUM = 'MEDIUM'
    RISK_HIGH = 'HIGH'
    RISK_CHOICES = [
        (RISK_NONE, 'Yok'),
        (RISK_LOW, 'Düşük'),
        (RISK_MEDIUM, 'Orta'),
        (RISK_HIGH, 'Yüksek'),
    ]

    id = models.CharField(max_length=64, primary_key=True)
    diary_entry = models.ForeignKey(
        DiaryEntry,
        related_name='analysis_results',
        on_delete=models.CASCADE,
    )
    analysis_kind = models.CharField(max_length=64, default='risk_v1')
    emotion_label = models.CharField(max_length=64, default='neutral')
    intensity = models.CharField(max_length=16, choices=INTENSITY_CHOICES, default=INTENSITY_LOW)
    risk_level = models.CharField(max_length=16, choices=RISK_CHOICES, default=RISK_LOW)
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
    TYPE_RISK_ALERT = 'RISK_ALERT'
    TYPE_SYSTEM_INFO = 'SYSTEM_INFO'
    TYPE_CHOICES = [
        (TYPE_RISK_ALERT, 'Risk uyarısı'),
        (TYPE_SYSTEM_INFO, 'Sistem bilgisi'),
    ]

    CHANNEL_IN_APP = 'IN_APP'
    CHANNEL_EMAIL = 'EMAIL'
    CHANNEL_WEB_PUSH = 'WEB_PUSH'
    CHANNEL_SMS = 'SMS'
    CHANNEL_WHATSAPP = 'WHATSAPP'
    CHANNEL_CHOICES = [
        (CHANNEL_IN_APP, 'Uygulama içi'),
        (CHANNEL_EMAIL, 'E-posta'),
        (CHANNEL_WEB_PUSH, 'Web push'),
        (CHANNEL_SMS, 'SMS'),
        (CHANNEL_WHATSAPP, 'WhatsApp'),
    ]

    STATUS_PENDING = 'PENDING'
    STATUS_SENT = 'SENT'
    STATUS_FAILED = 'FAILED'
    STATUS_READ = 'READ'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Beklemede'),
        (STATUS_SENT, 'Gönderildi'),
        (STATUS_FAILED, 'Başarısız'),
        (STATUS_READ, 'Okundu'),
    ]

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
    type = models.CharField(max_length=32, choices=TYPE_CHOICES, default=TYPE_SYSTEM_INFO)
    channel = models.CharField(max_length=32, choices=CHANNEL_CHOICES, default=CHANNEL_IN_APP)
    status = models.CharField(max_length=32, choices=STATUS_CHOICES, default=STATUS_PENDING)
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


class ConsentRecord(TimestampedModel):
    """KVKK aydınlatma + Açık Rıza onaylarının denetlenebilir izi (NFR-2, NFR-7).

    Her başarılı login/register'da iki satır oluşur (KVKK + AÇIK_RIZA).
    revoked_at NULL olan satırlar etkin (yürürlükteki) onay sayılır; revoked_at
    set edildiğinde onay geri alınmış (revoked) demektir.
    """

    KIND_KVKK = 'KVKK'
    KIND_OPEN_CONSENT = 'OPEN_CONSENT'
    KIND_CHOICES = [
        (KIND_KVKK, 'KVKK Aydınlatma Onayı'),
        (KIND_OPEN_CONSENT, 'Açık Rıza Beyanı'),
    ]
    SOURCE_LOGIN = 'login'
    SOURCE_REGISTER = 'register'
    SOURCE_CHOICES = [
        (SOURCE_LOGIN, 'Giriş'),
        (SOURCE_REGISTER, 'Kayıt'),
    ]

    id = models.CharField(max_length=64, primary_key=True)
    # Custom user modeli henüz yok; (role, username) denormalize tutuluyor.
    # P0.1 ile birlikte FK'a refactor edilecek.
    user_role = models.CharField(max_length=16)
    user_key = models.CharField(max_length=150, db_index=True)
    user_full_name = models.CharField(max_length=255, blank=True, default='')
    kind = models.CharField(max_length=32, choices=KIND_CHOICES)
    consent_version = models.CharField(max_length=32, default='v1')
    given_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=1024, blank=True, default='')
    source = models.CharField(max_length=32, choices=SOURCE_CHOICES, default=SOURCE_LOGIN)

    class Meta:
        ordering = ['-given_at']
        indexes = [
            models.Index(fields=['user_role', 'user_key', 'kind'], name='consent_user_kind_idx'),
            models.Index(fields=['given_at'], name='consent_given_at_idx'),
        ]

    def __str__(self) -> str:
        return f'{self.user_role}:{self.user_key}:{self.kind}@{self.given_at:%Y-%m-%d %H:%M}'


class PatientSchedule(TimestampedModel):
    """Danışan kayıt sıklığı (FR-10).

    Doktor danışanına günlük veya N-günde-bir kayıt hatırlatması atar.
    Celery beat task (`clinicui.tasks.send_missed_record_reminders`) periyodik
    olarak aktif schedule'ları tarar ve `reminder_hour` geçmiş + bugün kayıt
    yok olan danışanlar için `SYSTEM_INFO` Notification (IN_APP) üretir.

    Idempotency: stable_id `(patient.id|YYYY-MM-DD)` ile günlük tek satır
    garantisi — beat task tekrar koştuğunda çoğalmaz.

    `WEEKLY` modu bilinçli olarak kapsam dışı: "haftada hangi günler" şeması
    (`days_of_week` JSON) ek karmaşıklık getiriyor; demoda gerekmedi. P1
    iyileştirmesi olarak eklenebilir.
    """

    KIND_DAILY = 'DAILY'
    KIND_EVERY_N_DAYS = 'EVERY_N_DAYS'
    KIND_CHOICES = [
        (KIND_DAILY, 'Her gün'),
        (KIND_EVERY_N_DAYS, 'N günde bir'),
    ]

    id = models.CharField(max_length=64, primary_key=True)
    # OneToOne: bir danışanın aktif tek schedule'ı olur. Versiyonlama (geçmiş
    # schedule'ları sakla) demo kapsamı dışında.
    patient = models.OneToOneField(
        Patient,
        related_name='schedule',
        on_delete=models.CASCADE,
    )
    # Atayan doktor; doktor silinse de schedule (active=False yapılabilir veya
    # yeni doktor tarafından devralınır) DB'de kalabilsin. Patient zaten
    # doctor'a PROTECT bağlı; bu alan sadece "kim atadı" audit izi.
    created_by = models.ForeignKey(
        'User',
        related_name='+',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    frequency_kind = models.CharField(
        max_length=16,
        choices=KIND_CHOICES,
        default=KIND_DAILY,
    )
    # DAILY için 1; EVERY_N_DAYS için 2-30 aralığı (serializer-level validation).
    # DB constraint genel sınır (1-30) — Django/serializer hata vermezse de
    # bozuk veri girmesin.
    frequency_value = models.PositiveSmallIntegerField(default=1)
    reminder_hour = models.TimeField()
    active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ['-updated_at']
        indexes = [
            models.Index(fields=['active', 'reminder_hour'], name='schedule_active_hour_idx'),
        ]
        constraints = [
            models.CheckConstraint(
                check=models.Q(frequency_value__gte=1) & models.Q(frequency_value__lte=30),
                name='schedule_frequency_value_range',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.patient.full_name} {self.frequency_kind}/{self.frequency_value}@{self.reminder_hour}'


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
