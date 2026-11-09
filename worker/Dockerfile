# syntax=docker/dockerfile:1
# Build-Kontext ist der Repo-Root: das Image enthält den Worker (worker/) und alle Crawler (crawlers/)
FROM python:3.13-slim

WORKDIR /app

# base: requests/bs4/lxml; media: zusätzlich Bild-Decoder aus requirements-media.txt (siehe crawlers.yaml)
ARG VARIANT=base
COPY worker/requirements*.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install -r requirements.txt \
    && if [ "$VARIANT" != base ]; then pip install -r "requirements-$VARIANT.txt"; fi \
    # Kein Brotli-Decoder im Image (CVE-2026-111497, siehe docs/HARDENING.md): Build bricht ab, falls eine Abhängigkeit ihn nachzieht
    && ! pip show brotli brotlicffi brotlipy >/dev/null 2>&1

# media: Schrift für die Webcam-GIFs (033) und ein beschreibbarer Ordner für das SQLite-Volume (033)
RUN if [ "$VARIANT" = media ]; then \
        apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core \
        && rm -rf /var/lib/apt/lists/* \
        && mkdir -p /data && chmod 1777 /data; \
    fi

# Worker: main.py, runtime/, workflows/, engine/ (Generic Scraper), ui-kit/, lib/helpers.py
COPY worker/ .
# Crawler: crawlers/<id>/ mit config.yaml, workflow.py oder script.py samt Assets
COPY crawlers/ crawlers/

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
# Der Container läuft per Compose mit fremder UID ohne Home; /tmp ist dort ein tmpfs
ENV HOME=/tmp
ENV CRAWLERS_ROOT=/app/crawlers
ENV OUTPUT_ROOT=/app/output
ENV UI_KIT_DIR=/app/ui-kit
ENV SCRIPT_PYTHONPATH=/app/lib

CMD ["python", "main.py"]
