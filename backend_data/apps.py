from django.apps import AppConfig


class BackendDataConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "backend_data"

    def ready(self):
        # Avoid database access during app initialization.
        # Schema updates should be handled by migrations.
        return None
