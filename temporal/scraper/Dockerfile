# syntax=docker/dockerfile:1
FROM python:3.13-slim

WORKDIR /app

# base: requests/bs4/lxml; media: zusätzlich Bild-Decoder aus requirements-media.txt (siehe crawlers.yaml)
ARG VARIANT=base
COPY temporal/scraper/requirements*.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install -r requirements.txt \
    && if [ "$VARIANT" != base ]; then pip install -r "requirements-$VARIANT.txt"; fi \
    # Kein Brotli-Decoder im Image (CVE-2026-111497, siehe docs/HARDENING.md): Build bricht ab, falls eine Abhängigkeit ihn nachzieht
    && ! pip show brotli brotlicffi brotlipy >/dev/null 2>&1

COPY temporal/scraper/ .
# Engine des Generic Scrapers für die Config-Crawler (eine Quelle mit base_images/generic_scraper)
COPY base_images/generic_scraper/scraper.py base_images/generic_scraper/config_loader.py base_images/generic_scraper/date_helpers.py ./
# Unveränderte script.py der alten Crawler-Container (Lift and Shift, crawlers/script); Auswahl in Dockerfile.dockerignore
COPY docker_instances/ /app/scripts/
# Gemeinsames UI-Kit der HTML-Crawler (früher im Base-Image python_basic_crawler)
COPY base_images/python_basic_crawler/goslar-ui.css base_images/python_basic_crawler/goslar-ui.js /app/ui-kit/
# helpers.py des alten Base-Images (019, 040 importieren es)
COPY base_images/python_basic_crawler/helpers.py /app/lib/

# media: Schrift für die Webcam-GIFs (033) und ein beschreibbarer Ordner für das SQLite-Volume (033)
RUN if [ "$VARIANT" = media ]; then \
        apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core \
        && rm -rf /var/lib/apt/lists/* \
        && mkdir -p /data && chmod 1777 /data; \
    fi

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
# Der Container läuft per Compose mit fremder UID ohne Home; /tmp ist dort ein tmpfs
ENV HOME=/tmp
ENV SCRIPTS_ROOT=/app/scripts
ENV OUTPUT_ROOT=/app/output
ENV UI_KIT_DIR=/app/ui-kit
ENV SCRIPT_PYTHONPATH=/app/lib

CMD ["python", "main.py"]
