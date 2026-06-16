# HekimPlus Backend — Roadmap & Session Handoff

> **What this is:** a cold-start handoff so the *next* chat session (or you) can continue
> the backend-improvement work without re-deriving context. Read sections 0–2 first, then
> pick a task from section 3. Every task lists **Problem → Why → Approach → Files → Reuse →
> Verification → Effort** so the reasoning travels with the instruction.
>
> Ranking lens: **biggest-risk-first** (the chosen prioritization). Created 2026-06-15.

---

## 0. How to use this document
1. Read **§1 Current state** and **§2 Environment** (how to run/test) first.
2. Each task in **§3** is self-contained — you can execute any one in isolation.
3. **§4** gives the recommended order and the logic behind it.
4. **§5** lists conventions so new code matches the existing codebase.

---

## 1. Current state — what's already done (and uncommitted)

Branch: **`backend-latest`**. Everything below is **WORKING but UNCOMMITTED** in the working
tree. The full suite is green: **98 tests pass** (`DJANGO_DEBUG=True .venv/bin/python manage.py test backend_data`).

| Area | State | Notes |
|------|-------|-------|
| Ali's AI/sentiment work | **Integrated** | `918c085` fast-forwarded into `backend-latest`; demo uses mock backend so his Turkish mock-keyword work is what runs. |
| Docker stack | **PostgreSQL default, uncommitted** | `Dockerfile`, `docker-compose.yml`, `docker/entrypoint-web.sh`, `docker/entrypoint-migrate.sh`, `.dockerignore`, `DEMO.md`, `backend_data/demo_seed.py`. `docker compose up --build` now starts Postgres + Redis + one-shot migrate + web + worker + beat. |
| **T0 — IP rate limiting** | **DONE this session, uncommitted** | Biggest-risk fix. See files below. |

**Files touched by the rate-limit work (the suggested first commit):**
- `clinicui/views.py` — `ip_ratelimit(...)` decorator + `_ratelimited_response()`; decorators on
  `login_view`, `register_view`, `phone_check_view`, `sms_verify_view`, `verify_view`,
  `save_daily_record`, `transcribe_audio_view`.
- `clinicui/settings.py` — `CACHES` (Redis w/ LocMemCache fallback), `RATELIMIT_ENABLE`,
  `RATELIMIT_RATES`.
- `requirements.txt` — `django-ratelimit>=4.1,<5.0`.
- `docker-compose.yml` — `REDIS_CACHE_URL` (db 1).
- `backend_data/tests/test_rate_limit.py` — new tests (incl. the cookie-clear-bypass proof).

> ⚠️ **Step 0 for the next session:** decide whether to **commit** the above. Recommended split:
> one commit for the rate-limit work, one for the Docker work (they're independent). The user
> has been deferring commits intentionally — confirm before committing/pushing.

---

## 2. Environment — how to run, test, and demo

- **Python venv:** `/Users/cobanmonur/Desktop/HekimPlus/.venv` → use `.venv/bin/python`.
- **Run tests:** `DJANGO_DEBUG=True .venv/bin/python manage.py test backend_data`
  (the `DJANGO_DEBUG=True` is required — settings raise if no `DJANGO_SECRET_KEY` and not DEBUG).
- **Single module:** `... manage.py test backend_data.tests.test_rate_limit -v2`.
- **Docker demo/product stack:** `docker compose up --build` → PostgreSQL-backed
  stack at http://localhost:8000 ; all accounts password `1234` ; flow + users
  in `DEMO.md`.
- **Test framework:** Django `TestCase` (not pytest). Tests live in `backend_data/tests/`.
- **Config model:** everything env-driven in `clinicui/settings.py` (`_env_bool` helper;
  `_database_settings()` requires PostgreSQL for normal runtime).

**Key facts the next session must keep in mind:**
- Demo runs **mock** backends (`STT_BACKEND=mock`, `MENTAL_HEALTH_SENTIMENT_BACKEND=mock`) — no
  torch/whisper at runtime. Docker now installs only `requirements-app.txt` by default; use
  `INSTALL_ML_DEPS=true` to add `requirements-ml.txt`.
- **Redis is already in the stack** (celery broker db 0, rate-limit cache db 1).
- **PostgreSQL is the database** (`psycopg[binary]==3.3.3`; compose sets
  `POSTGRES_DB/USER/PASSWORD/HOST/PORT` by default).
- Security baseline is strong: Argon2, CSRF posture, FK-based object access, OTP hardening, KVKK
  retention/consent/audit-log. Details in `docs/security_posture.md` and `docs/kvkk_policy.md`.

---

## 3. Prioritized backlog (each task is self-contained)

### 🥇 P-2.2 — KVKK consent-withdrawal API (Art. 11/g)  ·  Effort: S–M
- **Problem:** Self-service consent revocation exists **only** as a CLI command
  (`backend_data/management/commands/revoke_consent.py`). There is no authenticated endpoint/UI,
  so a user cannot withdraw consent themselves.
- **Why (logic):** KVKK **Article 11/g** legally requires a withdrawal path for a Turkish
  health app; a graduation jury evaluating KVKK compliance will specifically ask for it. It is
  also a **clean, contained task that reuses existing code** → high value / low risk.
- **Approach:**
  1. **Extract the revoke core** out of the management command into a reusable function so the
     command and the new endpoint share one implementation (DRY). Natural home:
     `clinicui/backend_core/storage.py`, next to the existing `record_user_consent(...)`
     (the capture side). Signature e.g. `revoke_user_consent(user_key, kind=None, role=None) -> dict`
     returning `{matched, revoked, skipped}`. Move the filter+`select_for_update`+`revoked_at=now`
     logic (currently `revoke_consent.py:66-89`) there; have the command call it.
  2. **Add a DRF view** `ConsentRevokeAPIView` (POST-only, `IsAuthenticated`) in
     `backend_data/api_views.py`. Derive `user_key`/`role` **from `request.user`** (never from the
     body) so a user can only revoke **their own** consent — avoids IDOR. Optional `kind` in body.
     Return the summary dict.
  3. **Route it** in `backend_data/api_urls.py` as `path('consent/revoke/', ConsentRevokeAPIView.as_view(), name='api-v1-consent-revoke')`.
  4. (Optional, frontend) a "Rızamı geri al" button on the profile page hitting this endpoint.
  5. **Note for later:** Art. 7 deletion/anonymization *after* revocation is still stubbed
     (the command docstring says so). Phase 1 = mark `revoked_at`; the deletion chain is a
     separate follow-up — don't scope-creep it here.
- **Files:** `clinicui/backend_core/storage.py`, `backend_data/api_views.py`,
  `backend_data/api_urls.py`, `backend_data/management/commands/revoke_consent.py` (refactor to
  call the shared fn), new test `backend_data/tests/test_consent_revoke_api.py`.
- **Reuse:** `ConsentRecord` model; `record_user_consent` (mirror its style); the existing
  command logic; existing test `test_consent_revocation.py` for fixtures/patterns.
- **Verification:** test that (a) an authenticated user revokes their own active consents →
  `revoked_at` set, idempotent on repeat; (b) a user **cannot** revoke another user's consent
  (no `user_key` in body is honored); (c) the management command still works (shared fn).
- **Effort:** small–medium (mostly wiring + one refactor).

### ✅ P-2.1 — PostgreSQL default compose stack (make `select_for_update` real)  ·  Done 2026-06-15
- **Problem:** `PatientScheduleAPIView` relies on `select_for_update()`
  (`backend_data/api_views.py:144`) for race-safety; the old Docker default used
  a single-file local database shared by web+worker+beat, which did not exercise
  those locks like production.
- **Why (logic):** It's a **data-integrity correctness** risk — concurrent schedule writes should
  run against PostgreSQL, and the project should truthfully claim a PostgreSQL database.
- **Approach:** `docker-compose.yml` now directly includes `postgres:16-alpine`, a
  named `postgres-data` volume, DB healthcheck, Postgres env, and a one-shot
  `migrate` service. `web` skips boot-time migrate/seed.
- **Files:** `docker-compose.yml`, `docker/entrypoint-web.sh`,
  `docker/entrypoint-migrate.sh`, `DEMO.md`, `README.md`, `.env.example`,
  `clinicui/settings.py`.
- **Reuse:** `_database_settings()` in `clinicui/settings.py` (already complete).
- **Verification:** `docker compose config`; runtime proof:
  `docker compose exec web python manage.py shell -c "from django.db import connection; print(connection.vendor)"`
  should print `postgresql`.
- **Remaining:** add a Postgres-only concurrency regression test when a real Postgres test service
  is available in CI/local automation.
- **Effort:** medium.

### 🥉 P-2.3 — Admin interface hardening  ·  Effort: S
- **Problem:** `/admin/` is registered (`clinicui/urls.py:44`) with no extra protection.
- **Why:** if a superuser is ever created, it's a high-value attack surface reachable by anyone.
- **Approach:** gate `/admin/` behind an env flag (disabled in the demo image), and/or an IP
  allowlist; never seed a superuser in `seed_demo_data`. Low effort, defensible.
- **Files:** `clinicui/urls.py`, `clinicui/settings.py`.
- **Verification:** `/admin/` returns 404/forbidden when disabled; still reachable when explicitly enabled.

### Tier 3 — Test coverage (regression safety)
- **P-3.1** ~Half the API surface is untested: `/me/`, `/doctor/patients/`, `/patient/history/`,
  `/schedule/` (PUT/DELETE), `/api/notifications/`. → DRF `APIClient` tests **including cross-user
  IDOR negative cases**. *Why:* locks in the access-control guarantees before refactors. Effort M.
- **P-3.2** No tests for STT/sentiment fallback error paths or concurrent schedule upsert. Effort S.

### Tier 4 — Production-hardening / ops
- **P-4.1 Slim the 8.8 GB image.** Partial done: Docker installs `requirements-app.txt` by default
  and only adds `requirements-ml.txt` when `INSTALL_ML_DEPS=true`. Remaining: measure rebuilt image,
  consider multi-stage/prod target, and tune native library layers. Effort S-M.
- **P-4.2** OTP hash is unsalted SHA-256 → `hmac(SECRET_KEY, code)`. Mitigated today (in-memory
  session, 180 s expiry); small defensible upgrade. Effort S.
- **P-4.3** Audio MIME validated by header only → add `python-magic` magic-byte sniffing. Effort S.
- **P-4.4** Ops polish: make migration job the production/default path too, container CPU/mem
  limits, `GUNICORN_WORKERS` from `nproc`, request-ID log tracing, Celery dead-letter handling. Effort M.

### Tier 5 — Code quality / maintainability
- **P-5.1** Decompose `run_analysis_for_entry` (157 lines, `storage.py:688-844`) and large files
  (`storage.py` ~1125, `views.py` ~1699) into a small service layer. *Why:* testability. Effort L.
- **P-5.2** Denormalized `patient_name`/`doctor_name` can go stale on rename → update-on-save
  signal or a test documenting intended behavior. Effort S.
- **P-5.3** Minor N+1 in `send_missed_record_reminders` (`tasks.py:110`, one `.exists()` per active
  schedule). Verified real, low impact → batch into one query. Effort S.

---

## 4. Recommended order & the logic

1. **Commit the T0 rate-limit work** (and probably the Docker work) — checkpoint before new work.
2. **P-2.2 consent withdrawal** — highest *combined* risk+value: a legal KVKK requirement, the
   most jury-relevant gap, and it cleanly reuses existing code. Best ROI next.
3. **P-2.1 Postgres profile** — removes the only real data-integrity correctness risk; unlocks
   meaningful concurrency tests.
4. **P-2.3 admin hardening** — quick, closes a standing attack surface.
5. **Tier 3 tests (P-3.1)** — lock in access-control guarantees *before* the Tier 5 refactors.
6. **P-4.1 image slim** — high convenience for demos; do before the jury if time allows.
7. Remaining Tier 4 / Tier 5 as time permits.

The thread: finish the **risk/compliance** items (Tier 2) → **freeze behavior with tests**
(Tier 3) → then **optimize/refactor** (Tier 4/5) on a safety net.

---

## 5. Conventions to follow (so new code matches)
- **Env-driven config** via `os.environ` + `_env_bool`; safe production defaults.
- **Turkish comments** explaining *why* (the codebase documents rationale, often with `P#`/`T#`/`FR-#`
  tags) — match that density and the Turkish/English split (domain terms in Turkish).
- **DRF** for `/api/v1/*` (class views + serializers + `permission_classes`); function views for the
  legacy session UI. New API work → DRF, mirror `api_views.py`/`serializers.py` patterns.
- **Idempotency + audit-preserving** mutations (e.g. `update_or_create`, `revoked_at` instead of
  delete). Don't hard-delete KVKK records.
- **Tests:** Django `TestCase`, fixtures inline, `@override_settings` for config-dependent paths,
  `cache.clear()` in set/tearDown when touching the cache.
- **Access control:** derive identity from `request.user`, never trust body-supplied keys (IDOR).

---

## 6. Open decisions for the user (answer when assigning the next mission)
- **Commit now?** Rate-limit + Docker work are uncommitted. Commit/push, or keep deferring?
- **Which task next?** Recommended P-2.2; you may choose otherwise.
- **Target bar reminder:** roadmap is "full, prioritized" toward a strong bitirme demo; not all
  Tier 4/5 items are needed for the jury.
