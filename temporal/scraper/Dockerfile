# syntax=docker/dockerfile:1
FROM python:3.13-slim

WORKDIR /app

COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install -r requirements.txt \
    # Kein Brotli-Decoder im Image (CVE-2026-111497, siehe docs/HARDENING.md): Build bricht ab, falls eine Abhängigkeit ihn nachzieht
    && ! pip show brotli brotlicffi brotlipy >/dev/null 2>&1

COPY . .

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
# Der Container läuft per Compose mit fremder UID ohne Home; /tmp ist dort ein tmpfs
ENV HOME=/tmp

CMD ["python", "main.py"]
