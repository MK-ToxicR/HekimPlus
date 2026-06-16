from __future__ import annotations

from django.db import transaction
from django.db.models import Prefetch
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from backend_data.models import AnalysisResult, DiaryEntry, Doctor, Patient, PatientSchedule, User
from backend_data.permissions import IsDoctorUser
from backend_data.serializers import (
    ConsentRevokeSerializer,
    DiaryEntryDoctorSerializer,
    DiaryEntryPatientSerializer,
    DoctorProfileSerializer,
    HekimTokenObtainPairSerializer,
    PatientProfileSerializer,
    PatientScheduleSerializer,
    PatientSummarySerializer,
    UserSerializer,
)
from backend_data.utils import stable_id
from clinicui.backend_core.storage import revoke_user_consent
from clinicui.services.notify.sms import send_sms


def _doctor_for_user(user: User) -> Doctor | None:
    """User → Doctor profile lookup.

    P0 sıkılaştırması: username-fallback yalnız profili henüz bir User'a
    bağlanmamış (orphan) Doctor satırlarını yakalar. Önceki sürümde başka
    bir User'a bağlı, username'i de eşleşen bir Doctor satırı yanlış
    sahibine dönebiliyordu. Migration 0006 sonrası fallback teorik olarak
    ölü; defansif olarak tutuluyor.
    """
    return (
        Doctor.objects.filter(user=user).first()
        or Doctor.objects.filter(user__isnull=True, username=user.username).first()
    )


def _patient_for_user(user: User) -> Patient | None:
    """User → Patient profile lookup. _doctor_for_user ile aynı sıkılaştırma."""
    qs = Patient.objects.select_related('doctor')
    return (
        qs.filter(user=user).first()
        or qs.filter(user__isnull=True, username=user.username).first()
    )


def _analysis_prefetch() -> Prefetch:
    return Prefetch('analysis_results', queryset=AnalysisResult.objects.order_by('-created_at'), to_attr='api_analysis_results')


def _diary_prefetch() -> Prefetch:
    # Hasta kartında son kayıt hızlı gelsin diye diary + analysis tek prefetch hattında toplanır.
    return Prefetch(
        'diary_entries',
        queryset=DiaryEntry.objects.prefetch_related(_analysis_prefetch()).order_by('-event_timestamp', '-created_at'),
        to_attr='api_diary_entries',
    )


class HekimTokenObtainPairView(TokenObtainPairView):
    serializer_class = HekimTokenObtainPairSerializer
    # P1-4: login brute-force koruma. Anon istekler `jwt_token` scope'una
    # düşer; default `anon` (20/min) yerine sıkı bir kova (10/min) uygulanır.
    throttle_scope = 'jwt_token'


class MeAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        profile = None
        if request.user.role == User.ROLE_DOCTOR:
            doctor = _doctor_for_user(request.user)
            profile = DoctorProfileSerializer(doctor).data if doctor else None
        elif request.user.role == User.ROLE_PATIENT:
            patient = _patient_for_user(request.user)
            profile = PatientProfileSerializer(patient).data if patient else None
        return Response({'user': UserSerializer(request.user).data, 'profile': profile})


class DoctorPatientsAPIView(APIView):
    permission_classes = [IsAuthenticated, IsDoctorUser]

    def get(self, request):
        doctor = _doctor_for_user(request.user)
        if not doctor:
            raise PermissionDenied('Doctor profile not found.')
        patients = (
            Patient.objects
            .filter(doctor=doctor, approved=True)
            .select_related('doctor')
            .prefetch_related(_diary_prefetch())
            .order_by('full_name')
        )
        return Response({'items': PatientSummarySerializer(patients, many=True).data})


class PatientScheduleAPIView(APIView):
    """FR-10 — Danışan kayıt sıklığı atama endpoint'i.

    GET: doktor kendi danışanının schedule'ını çeker (`{'schedule': null}` yoksa).
    PUT: schedule oluştur/güncelle (upsert; doktor `created_by`'ya yazılır).
    DELETE: schedule'ı pasifleştir (soft delete — `active=False`).

    Yetki: yalnız `IsDoctorUser`; başka doktorun danışanı için 404 (kaynak
    varlığını sızdırmamak için 403 yerine 404 — audio endpoint'le aynı pattern).
    """

    permission_classes = [IsAuthenticated, IsDoctorUser]
    # P1-4: PUT/DELETE mutasyon spam'ını sınırla (FR-10 mutate). GET de aynı
    # kovayı paylaşır — doktorun normal kullanımında erişilemez bir tavan.
    throttle_scope = 'schedule_write'

    def _get_patient_for_doctor(self, request, patient_key: str) -> Patient:
        # P0 sıkılaştırması: _doctor_for_user ile aynı kural — username-fallback
        # yalnız orphan Doctor satırlarını yakalar.
        doctor = _doctor_for_user(request.user)
        if not doctor:
            raise PermissionDenied('Doctor profile not found.')
        patient = Patient.objects.filter(doctor=doctor, username=patient_key).first()
        if not patient:
            raise NotFound('Patient not found.')
        return patient

    def get(self, request, patient_key: str):
        patient = self._get_patient_for_doctor(request, patient_key)
        schedule = PatientSchedule.objects.filter(patient=patient).first()
        if schedule is None:
            return Response({'schedule': None})
        return Response({'schedule': PatientScheduleSerializer(schedule).data})

    def put(self, request, patient_key: str):
        # P0 sıkılaştırması: schedule upsert tek transaction içinde + Patient
        # satırı select_for_update ile kilitlenir. İki paralel PUT (aynı doktor,
        # aynı danışan) artık birbirini bekler — OneToOneField IntegrityError
        # race'i kapanır.
        with transaction.atomic():
            patient = self._get_patient_for_doctor(request, patient_key)
            # Kilit satırına dönmek için tek seferlik bir select_for_update.
            Patient.objects.select_for_update().filter(pk=patient.pk).first()

            serializer = PatientScheduleSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            validated = serializer.validated_data
            schedule, created = PatientSchedule.objects.update_or_create(
                patient=patient,
                defaults={
                    'id': stable_id('schedule', patient.id),
                    'frequency_kind': validated.get('frequency_kind', PatientSchedule.KIND_DAILY),
                    'frequency_value': validated.get('frequency_value', 1),
                    'reminder_hour': validated['reminder_hour'],
                    'active': validated.get('active', True),
                    'created_by': request.user,
                },
            )
        return Response(
            {
                'schedule': PatientScheduleSerializer(schedule).data,
                'created': created,
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    def delete(self, request, patient_key: str):
        patient = self._get_patient_for_doctor(request, patient_key)
        updated = PatientSchedule.objects.filter(patient=patient).update(active=False)
        if not updated:
            raise NotFound('Schedule not found.')
        return Response(status=status.HTTP_204_NO_CONTENT)


class PatientHistoryAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role == User.ROLE_DOCTOR:
            doctor = _doctor_for_user(request.user)
            if not doctor:
                raise PermissionDenied('Doctor profile not found.')
            patient_key = (request.query_params.get('patient_key') or '').strip()
            if not patient_key:
                raise ValidationError({'patient_key': 'This query parameter is required for doctor users.'})
            patient = Patient.objects.filter(doctor=doctor, username=patient_key).first()
            if not patient:
                raise NotFound('Patient not found.')
            serializer_class = DiaryEntryDoctorSerializer
        elif request.user.role == User.ROLE_PATIENT:
            patient = _patient_for_user(request.user)
            if not patient:
                raise PermissionDenied('Patient profile not found.')
            serializer_class = DiaryEntryPatientSerializer
        else:
            raise PermissionDenied('Unsupported role.')

        diaries = (
            DiaryEntry.objects
            .filter(patient=patient)
            .prefetch_related(_analysis_prefetch())
            .order_by('-event_timestamp', '-created_at')[:12]
        )
        return Response({'patient': PatientProfileSerializer(patient).data, 'items': serializer_class(diaries, many=True).data})


class ConsentRevokeAPIView(APIView):
    """KVKK madde 11/g — açık rızanın self-service geri alınması (revocation).

    Madde 11/g, ilgili kişiye "kişisel verilerin işlenmesini gerektiren
    sebeplerin ortadan kalkması hâlinde" rızasını geri çekme hakkı tanır. Bu
    endpoint o hakkın CLI dışındaki (yalnız `revoke_consent` komutu vardı)
    runtime karşılığıdır: kullanıcı kendi etkin onaylarını tek POST ile geri
    alabilir.

    Yetki: yalnız `IsAuthenticated`. Hem doktor hem danışan KENDİ onayını geri
    alabilir — role kısıtı YOK. Kimlik (user_key/role) yalnız `request.user`'dan
    türetilir; gövdeden ASLA okunmaz (IDOR koruması — bir kullanıcı başkasının
    onayını geri alamaz).

    Geri alma audit-koruyucudur: satır silinmez, yalnız `revoked_at` damgalanır.
    İdempotenttir: zaten geri alınmış onaylar için tekrar POST 0 sayısıyla yine
    200 döner (no-op bir başarıdır).
    """

    permission_classes = [IsAuthenticated]
    # P-2.2: onay-yazımı (geri alma) mutasyon spam'ını sınırla.
    throttle_scope = 'consent_write'

    def post(self, request):
        serializer = ConsentRevokeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        kind = serializer.validated_data.get('kind')

        # Kimlik yalnız request.user'dan; gövdedeki hiçbir alan kullanıcıyı
        # seçemez (IDOR önlemi).
        result = revoke_user_consent(
            user_key=request.user.username,
            user_role=request.user.role,
            kind=kind or None,
        )
        return Response({'revoked': result['revoked'], 'kind': kind or 'ALL'})


class TestSMSAPIView(APIView):
    """Authenticated SMS smoke-test endpoint for Twilio integration.

    Kullanım: POST /api/v1/notifications/sms/test/
    Body opsiyonel: {"phone": "+905...", "message": "..."}

    Telefon gövdede verilmezse kullanıcının Doctor/Patient profilindeki telefon
    alınır. Endpoint yalnız kısa test mesajı gönderir; klinik transcript/PII
    içermez. TWILIO_ENABLED=False ise provider `twilio-disabled` döner.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        phone = str(request.data.get('phone') or '').strip()

        if not phone and request.user.role == User.ROLE_DOCTOR:
            doctor = _doctor_for_user(request.user)
            phone = (getattr(doctor, 'phone', '') or '').strip() if doctor else ''
        elif not phone and request.user.role == User.ROLE_PATIENT:
            patient = _patient_for_user(request.user)
            phone = (getattr(patient, 'phone', '') or '').strip() if patient else ''

        if not phone:
            return Response(
                {'error': 'Telefon numarası bulunamadı.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        message = str(request.data.get('message') or 'Hekim+ test SMS bildirimi.').strip()
        result = send_sms(phone, message)
        http_status = status.HTTP_202_ACCEPTED if result.success else status.HTTP_400_BAD_REQUEST
        return Response(
            {
                'ok': result.success,
                'provider': result.provider,
                'status': result.status,
                'message_sid': result.message_sid,
                'error': result.error,
            },
            status=http_status,
        )


class LogoutAPIView(APIView):
    """JWT logout — refresh token'ı blacklist'e atar.

    JWT stateless'tır: sunucu tarafında oturum yoktur, dolayısıyla "logout"
    erişim token'ını anında öldüremez (kısa ömürlü, doğal olarak expire olur).
    Anlamlı logout = refresh token'ı blacklist'e koymak; böylece istemci o
    refresh ile yeni access üretemez.

    Logout ARTIK canlı access token gerektirmez (AllowAny): revokasyonun
    kimliği refresh token'ın kendisidir — onu bilmek = onu iptal etme yetkisi.
    30 dk'lık access süresi dolmuşsa bile kullanıcı refresh'ini geçersiz
    kılabilmeli (IsAuthenticated olsaydı 401 alır, blacklist hiç çalışmazdı).
    AllowAny güvenli: bir saldırgan başkasının refresh'ini ancak o token'ı ele
    geçirmişse blacklist'leyebilir — ki o durumda token zaten sızmış demektir,
    blacklist'lemek mağdurun lehinedir.
    """

    permission_classes = [AllowAny]

    def post(self, request):
        # Kimlik gövdedeki başka alandan değil, refresh token'ın kendisinden
        # gelir; o yüzden yalnız 'refresh'i okuyup doğruluyoruz.
        raw = request.data.get('refresh')
        if not raw:
            return Response({'detail': 'Refresh token is required.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            RefreshToken(raw).blacklist()
        except TokenError:
            # Geçersiz/expired/zaten-blacklist'li refresh: 400, gövde bozuk.
            return Response({'detail': 'Invalid or expired refresh token.'}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_205_RESET_CONTENT)
