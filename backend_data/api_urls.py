from __future__ import annotations

from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from backend_data.api_views import (
    ConsentRevokeAPIView,
    DoctorPatientsAPIView,
    HekimTokenObtainPairView,
    LogoutAPIView,
    MeAPIView,
    PatientHistoryAPIView,
    PatientScheduleAPIView,
    TestSMSAPIView,
)


urlpatterns = [
    path('auth/token/', HekimTokenObtainPairView.as_view(), name='api-v1-token-obtain'),
    path('auth/token/refresh/', TokenRefreshView.as_view(), name='api-v1-token-refresh'),
    path('auth/logout/', LogoutAPIView.as_view(), name='api-v1-token-logout'),
    path('me/', MeAPIView.as_view(), name='api-v1-me'),
    path('doctor/patients/', DoctorPatientsAPIView.as_view(), name='api-v1-doctor-patients'),
    path(
        'doctor/patients/<str:patient_key>/schedule/',
        PatientScheduleAPIView.as_view(),
        name='api-v1-patient-schedule',
    ),
    path('patient/history/', PatientHistoryAPIView.as_view(), name='api-v1-patient-history'),
    path('consent/revoke/', ConsentRevokeAPIView.as_view(), name='api-v1-consent-revoke'),
    path('notifications/sms/test/', TestSMSAPIView.as_view(), name='api-v1-test-sms'),
]
