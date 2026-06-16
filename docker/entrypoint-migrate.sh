#!/usr/bin/env sh
# One-shot migration job for compose variants that should not run schema changes
# inside the long-running web process.
set -e

is_enabled() {
    case "$(printf '%s' "${1:-}" | tr '[:upper:]' '[:lower:]')" in
        1|true|yes|on) return 0 ;;
        *) return 1 ;;
    esac
}

echo "[migrate] migrate..."
python manage.py migrate --noinput

if is_enabled "${RUN_DEMO_SEED:-true}"; then
    echo "[migrate] seed_demo_data (idempotent)..."
    python manage.py seed_demo_data
else
    echo "[migrate] seed_demo_data skipped (RUN_DEMO_SEED=${RUN_DEMO_SEED})"
fi
