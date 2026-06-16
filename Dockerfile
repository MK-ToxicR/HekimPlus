# HekimPlus backend — jüri demo imajı (LOKAL kullanım; production değil).
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# curl: compose healthcheck'leri /readyz'i yoklamak için kullanır.
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# Önce requirements → bağımlılık katmanı kod değişiminde yeniden kurulmaz (cache).
# STT artık ürün yolunda gerçek faster-whisper ile gelir; sentiment/diğer ağır ML
# paketleri ayrı flag'de kalır ki STT kurulumu ilgisiz torch yükünü zorunlu kılmasın.
ARG INSTALL_STT_DEPS=true
ARG INSTALL_ML_DEPS=false
COPY requirements.txt requirements-app.txt requirements-stt.txt requirements-ml.txt ./
RUN pip install -r requirements-app.txt \
    && if [ "$INSTALL_STT_DEPS" = "true" ]; then pip install -r requirements-stt.txt; fi \
    && if [ "$INSTALL_ML_DEPS" = "true" ]; then pip install -r requirements-ml.txt; fi

COPY . .

# Statikleri topla (WhiteNoise runtime'da buradan servis eder). Build sırasında
# gerçek DB bağlantısı gerekmez; settings modülünün Postgres env guard'ını geçmek
# için dummy değerler verilir. Runtime DB env'i compose tarafından ezilir.
RUN DJANGO_DEBUG=True \
    POSTGRES_DB=collectstatic \
    POSTGRES_USER=collectstatic \
    POSTGRES_PASSWORD=collectstatic \
    POSTGRES_HOST=127.0.0.1 \
    POSTGRES_PORT=5432 \
    python manage.py collectstatic --noinput

RUN chmod +x docker/entrypoint-web.sh docker/entrypoint-migrate.sh

EXPOSE 8000

# Varsayılan komut = web servisi. Worker/beat compose'da `command:` ile ezilir.
CMD ["./docker/entrypoint-web.sh"]
