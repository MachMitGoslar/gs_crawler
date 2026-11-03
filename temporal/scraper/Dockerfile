# syntax=docker/dockerfile:1
FROM python:3.13-slim

WORKDIR /app

COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install -r requirements.txt

COPY . .

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
# Der Container läuft per Compose mit fremder UID ohne Home; /tmp ist dort ein tmpfs
ENV HOME=/tmp

CMD ["python", "main.py"]
