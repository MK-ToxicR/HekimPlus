
from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from . import views

urlpatterns = [
    # Healthcheck endpoint'leri — auth'suz, K8s/Docker probe için.
    # /healthz: process alive; /readyz: DB + (celery modunda) Redis broker.
    path("healthz", views.healthz_view, name="healthz"),
    path("readyz", views.readyz_view, name="readyz"),

    path("", views.login_view),
    path("login/", views.login_view),
    path("register/", views.register_view),
    path("login/phone-check/", views.phone_check_view),
    path("login/sms/", views.sms_verify_view),
    path("login/verify/", views.verify_view),
    path("logout/", views.logout_view),

    path("api/theme/", views.set_theme),
    path("api/mental-health/chat/", views.api_mental_health_chat),
    path("api/daily-record/", views.save_daily_record),
    path("api/transcribe/", views.transcribe_audio_view),
    path("api/backend/doctor/patients/", views.api_backend_doctor_patients),
    path("api/backend/patient/history/", views.api_backend_patient_history),
    path("api/backend/diary/<str:diary_id>/audio/", views.api_backend_diary_audio),
    path("api/backend/ai-chat/log/", views.api_backend_log_ai_chat),
    path("api/notifications/", views.api_notifications),
    path("api/notifications/mark-read/", views.api_notifications_mark_read),
    path("api/v1/", include("backend_data.api_urls")),

    path("profile/", views.profile_view),

    path("doctor/patients/", views.doctor_patients),
    path("doctor/chat/", views.doctor_chat),
    path("doctor/record/", views.doctor_record),
    # P0: yalnız tek path. Eskiden duplicate `/doctor/approvals/approve/`
    # vardı; URL yüzeyini daraltmak için kaldırıldı (aynı view'a iki yol =
    # bir tanesini unutup csrf/method güçlendirmesini atlama riski).
    path("doctor/approve/", views.doctor_approve_patient),
    path("patient/chat/", views.patient_chat),
    path("patient/record/", views.patient_record),
]

# Admin yüzeyi yalnız env flag açıkken bağlanır (DJANGO_ADMIN_ENABLE).
# Kapalıyken /admin/ kayıtlı değildir → 404. Bkz. settings.ADMIN_ENABLE.
if settings.ADMIN_ENABLE:
    urlpatterns += [path("admin/", admin.site.urls)]
