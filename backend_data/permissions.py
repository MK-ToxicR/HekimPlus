from __future__ import annotations

from rest_framework.permissions import BasePermission

from backend_data.models import User


def user_role(user) -> str:
    return str(getattr(user, 'role', '') or '')


class IsDoctorUser(BasePermission):
    message = 'Doctor role is required.'

    def has_permission(self, request, view) -> bool:
        # JWT request.user artık canonical User modelidir; role alanı RBAC kaynağıdır.
        return bool(request.user and request.user.is_authenticated and user_role(request.user) == User.ROLE_DOCTOR)


class IsPatientUser(BasePermission):
    message = 'Patient role is required.'

    def has_permission(self, request, view) -> bool:
        return bool(request.user and request.user.is_authenticated and user_role(request.user) == User.ROLE_PATIENT)
