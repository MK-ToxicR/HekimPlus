from __future__ import annotations

from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from backend_data.models import AnalysisResult, ConsentRecord, DiaryEntry, Doctor, Patient, PatientSchedule, User
from clinicui.backend_core.storage import diary_audio_access_url


class HekimTokenObtainPairSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token['role'] = user.role
        token['username'] = user.username
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        data['user'] = UserSerializer(self.user).data
        return data


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('id', 'username', 'email', 'role', 'is_active', 'date_joined')


class DoctorProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = Doctor
        fields = ('id', 'username', 'full_name', 'title', 'specialty', 'phone', 'theme_preference')


class PatientProfileSerializer(serializers.ModelSerializer):
    doctor_id = serializers.CharField(source='doctor.id', read_only=True, allow_null=True)
    doctor_name = serializers.CharField(source='doctor.full_name', read_only=True, allow_null=True)

    class Meta:
        model = Patient
        fields = ('id', 'username', 'full_name', 'phone', 'approved', 'approved_at', 'doctor_id', 'doctor_name', 'theme_preference')


class AnalysisResultSerializer(serializers.ModelSerializer):
    class Meta:
        model = AnalysisResult
        fields = ('id', 'emotion_label', 'intensity', 'risk_level', 'risk_score', 'key_phrases_payload', 'source', 'created_at')


class DiaryEntryPatientSerializer(serializers.ModelSerializer):
    audio_url = serializers.SerializerMethodField()
    record_text = serializers.CharField(source='transcript_text')

    class Meta:
        model = DiaryEntry
        fields = ('id', 'created_at', 'updated_at', 'status', 'audio_url', 'record_text', 'stress', 'mood', 'sleep')

    def get_audio_url(self, obj: DiaryEntry) -> str:
        return diary_audio_access_url(obj)


class DiaryEntryDoctorSerializer(DiaryEntryPatientSerializer):
    analysis = serializers.SerializerMethodField()

    class Meta(DiaryEntryPatientSerializer.Meta):
        # Doktor endpoint'i FR-7 gereği analiz alanını taşır; patient serializer özellikle taşımaz.
        fields = DiaryEntryPatientSerializer.Meta.fields + ('analysis',)

    def get_analysis(self, obj: DiaryEntry):
        analyses = getattr(obj, 'api_analysis_results', None)
        analysis = analyses[0] if analyses else obj.analysis_results.order_by('-created_at').first()
        return AnalysisResultSerializer(analysis).data if analysis else None


class PatientScheduleSerializer(serializers.ModelSerializer):
    """FR-10 kayıt sıklığı sözleşmesi.

    DAILY → frequency_value=1; EVERY_N_DAYS → 2 ≤ frequency_value ≤ 30.
    Validation hem serializer'da hem DB CheckConstraint'inde — duplicate
    bilinçli (DB bozuk veriye karşı son savunma).
    """

    patient_username = serializers.CharField(source='patient.username', read_only=True)
    created_by_username = serializers.CharField(
        source='created_by.username', read_only=True, allow_null=True,
    )

    class Meta:
        model = PatientSchedule
        fields = (
            'id', 'patient_username', 'frequency_kind', 'frequency_value',
            'reminder_hour', 'active', 'created_by_username',
            'created_at', 'updated_at',
        )
        read_only_fields = (
            'id', 'patient_username', 'created_by_username',
            'created_at', 'updated_at',
        )

    def validate(self, attrs):
        kind = attrs.get('frequency_kind', PatientSchedule.KIND_DAILY)
        value = attrs.get('frequency_value', 1)
        if kind == PatientSchedule.KIND_DAILY and value != 1:
            raise serializers.ValidationError(
                {'frequency_value': 'DAILY modunda 1 olmalı.'}
            )
        if kind == PatientSchedule.KIND_EVERY_N_DAYS and not (2 <= value <= 30):
            raise serializers.ValidationError(
                {'frequency_value': 'EVERY_N_DAYS için 2 ile 30 arası bir değer girin.'}
            )
        return attrs


class PatientSummarySerializer(serializers.ModelSerializer):
    latest_record = serializers.SerializerMethodField()
    latest_analysis = serializers.SerializerMethodField()

    class Meta:
        model = Patient
        fields = ('id', 'username', 'full_name', 'phone', 'approved', 'latest_record', 'latest_analysis')

    def _latest_diary(self, obj: Patient):
        diaries = getattr(obj, 'api_diary_entries', None)
        return diaries[0] if diaries else obj.diary_entries.order_by('-event_timestamp', '-created_at').first()

    def get_latest_record(self, obj: Patient):
        diary = self._latest_diary(obj)
        return DiaryEntryDoctorSerializer(diary).data if diary else {}

    def get_latest_analysis(self, obj: Patient):
        diary = self._latest_diary(obj)
        if not diary:
            return {}
        analyses = getattr(diary, 'api_analysis_results', None)
        analysis = analyses[0] if analyses else diary.analysis_results.order_by('-created_at').first()
        return AnalysisResultSerializer(analysis).data if analysis else {}


class ConsentRevokeSerializer(serializers.Serializer):
    """KVKK madde 11/g — açık rıza geri-alma isteğinin gövde sözleşmesi.

    Tek opsiyonel alan: `kind`. Verilirse yalnız o onay türü (KVKK /
    OPEN_CONSENT) geri alınır; verilmezse kullanıcının tüm etkin onayları
    geri alınır. Kimlik (user_key/role) bilinçli olarak burada YOK — IDOR'u
    önlemek için view kimliği yalnız request.user'dan türetir.
    """

    kind = serializers.ChoiceField(choices=ConsentRecord.KIND_CHOICES, required=False)
