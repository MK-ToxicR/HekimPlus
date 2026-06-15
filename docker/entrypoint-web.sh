#!/usr/bin/env sh
# Web servisi boot akışı: default demo için şema migrate → demo seed → gunicorn.
# Postgres override'da migrate/seed ayrı one-shot service olarak koşar; bu script
# RUN_MIGRATIONS=False ve RUN_DEMO_SEED=False ile sadece gunicorn başlatır.
set -e

is_enabled() {
    case "$(printf '%s' "${1:-}" | tr '[:upper:]' '[:lower:]')" in
        1|true|yes|on) return 0 ;;
        *) return 1 ;;
    esac
}

if is_enabled "${RUN_MIGRATIONS:-true}"; then
    echo "[entrypoint] migrate..."
    python manage.py migrate --noinput
else
    echo "[entrypoint] migrate skipped (RUN_MIGRATIONS=${RUN_MIGRATIONS})"
fi

if is_enabled "${RUN_DEMO_SEED:-true}"; then
    echo "[entrypoint] seed_demo_data (idempotent)..."
    python manage.py seed_demo_data
else
    echo "[entrypoint] seed_demo_data skipped (RUN_DEMO_SEED=${RUN_DEMO_SEED})"
fi

echo "[entrypoint] starting gunicorn on 0.0.0.0:8000 ..."
exec gunicorn clinicui.wsgi:application \
    --bind 0.0.0.0:8000 \
    --workers "${GUNICORN_WORKERS:-3}" \
    --timeout "${GUNICORN_TIMEOUT:-120}" \
    --access-logfile - \
    --error-logfile -
