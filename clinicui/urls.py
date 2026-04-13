
from django.contrib import admin
from django.urls import path
from . import views

urlpatterns = [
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
    path("api/backend/doctor/patients/", views.api_backend_doctor_patients),
    path("api/backend/patient/history/", views.api_backend_patient_history),
    path("api/backend/ai-chat/log/", views.api_backend_log_ai_chat),
    path("api/notifications/", views.api_notifications),
    path("api/notifications/mark-read/", views.api_notifications_mark_read),

    path("profile/", views.profile_view),

    path("doctor/patients/", views.doctor_patients),
    path("doctor/chat/", views.doctor_chat),
    path("doctor/record/", views.doctor_record),
    path("doctor/approve/", views.doctor_approve_patient),
    path("patient/chat/", views.patient_chat),
    path("patient/record/", views.patient_record),

    path("doctor/approvals/approve/", views.doctor_approve_patient),

    path("admin/", admin.site.urls),
]
