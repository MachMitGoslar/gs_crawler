# Flask-API fürs Altstadtfest-Programm; der einzige Dienst außerhalb von Temporal
FROM python:3.13-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py crawler.py data.json ./
COPY templates/ templates/

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
# Der Container läuft per Compose mit fremder UID ohne Home; /tmp ist dort ein tmpfs
ENV HOME=/tmp
# Cache liegt im tmpfs (Root-Dateisystem ist schreibgeschützt)
ENV DATA_FILE=/tmp/data.json

EXPOSE 5000
CMD ["python", "app.py"]
