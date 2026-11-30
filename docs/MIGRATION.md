# Migration auf Temporal

Bis Ende 2026 lief jeder Crawler als eigener Container mit eigenem Scheduler (vorher cron). Jetzt laufen alle
Crawler als [Temporal](https://temporal.io)-Workflows in wenigen Worker-Containern. Die frühere Konsolidierung
auf den Generic Scraper steht in der Git-History dieser Datei.

## Vorher / Nachher

| | Vorher | Jetzt |
|---|---|---|
| Ausführung | ~22 Container, je einer pro Crawler bzw. Config-Verzeichnis | 6 Worker nach Risiko + Health-Worker (`compose.yaml`) |
| Takt | `scheduler.py` im Container, `ENV SCHEDULE` im Dockerfile | Temporal-Schedule pro Crawler, Zeit aus `crawlers.yaml` (UTC) |
| Fehler | stiller Exit, alte Datei bleibt liegen | Retries mit Backoff, roter Lauf in der Temporal-UI |
| Überwachung | Health Monitor (Flask, Port 5015) | Schedule `health-check` (Frische aller Ausgaben), Daily Health Check in der CI |
| Images | ein Image pro Crawler | `gs_crawler_temporal_worker` und `..._media` |
| Noch Container | – | `068_altstadtfest` (Flask-API, kein Crawler) |

Sicherheitsaspekte (Gruppen, Netze, Secrets): [HARDENING.md](HARDENING.md#temporal). Ordnerstruktur: [CONTRIBUTING.md](CONTRIBUTING.md#struktur).

## Wie ein Crawler auf Temporal läuft

In `crawlers.yaml`:

```yaml
  - id: "027_erster_freitag"
    schedule: "0 9 * * *"
    expected_files:
      - "027_erster_freitag/027-erster-freitag.json"
    implementation: custom
    runtime: temporal     # sonst: eigener Container (nur mit Dockerfile)
    worker: data          # Gruppe aus settings.temporal_workers
```

- **Config-Crawler** (`implementation: config`) laufen im Worker `generic` als `GenericScraperWorkflow`
  (`read_config` → `fetch_text` → `parse_page` → `write_outputs`). Retries optional per `retry:` in der Config-YAML;
  das Schema der YAML steht in `worker/engine/models.py`.
- **Eigene Crawler** laufen unverändert als `ScriptCrawlerWorkflow`: die Activity startet
  `crawlers/<id>/script.py` in einem eigenen Prozess mit minimaler Umgebung (`OUTPUT_DIR`, `UI_KIT_DIR`,
  eigene Secrets) und prüft danach, ob die `expected_files` neu geschrieben wurden. Optionen pro Crawler
  (`assets`, `env`, `secrets`) stehen in `crawlers.yaml`.
- **Eigene Workflows** (`crawlers/<id>/workflow.py`, z. B. 001, 014) teilen ihre Arbeit in mehrere Activities.
- Beim Start gleicht jeder Worker die Schedules seiner Gruppe mit `crawlers.yaml` ab: anlegen, Zeit ändern,
  bei `enabled: false` pausieren (eine Pause aus der UI bleibt bestehen), Schedules nicht mehr vorhandener
  Crawler löschen, hängende Läufe nach einem Gruppenwechsel beenden.

Nach Änderungen an `crawlers.yaml`: `./scripts/generate-all.sh`, dann die betroffenen Worker neu starten.

## Umstellung auf dem Server

Einmalig, als Hosting-User:

```bash
git pull
# .env ergänzen: POSTGRES_USER, POSTGRES_PASSWORD (neu), CRAWLER_UID/GID und Secrets wie bisher (siehe .env.example)
./scripts/init-output-dirs.sh

# Startet Postgres, Temporal, UI, Worker und 068. Der Projektname ist gs_crawler wie bisher,
# deshalb entfernt --remove-orphans die alten Crawler-Container dabei selbst
docker compose pull && docker compose up -d --remove-orphans
```

Danach läuft jeder Crawler einmal sofort (neue Schedules werden beim Anlegen einmal ausgelöst) und dann nach
seinem Takt. Kontrolle über die Temporal-UI per SSH-Tunnel:

```bash
ssh -L 8080:127.0.0.1:8080 <server>     # dann http://localhost:8080
```

Hinweise:
- `033_goslar24-7`: die SQLite-Datenbank startet im neuen Volume leer, die GIFs füllen sich in den nächsten Stunden.
- `httpdocs/crawler/000_health_monitor/` wird nicht mehr geschrieben und kann weg.
- Geänderte Ausgaben für Konsumenten: `031` schreibt `031-goslarer_geschichten_card.json` und
  `031-goslarer_geschichten_index.json` (vorher `031-goslarer_geschichten.json`), `019` zusätzlich
  `019_was_app_alle.json`.
- `072_karriere` speichert keine SVG-Logos mehr; alte SVGs in `072_logos/` löscht der nächste Lauf.

## Rückweg

Ein Crawler kann einzeln zurück in einen eigenen Container: `runtime`/`worker` entfernen, den Code mit
Dockerfile nach `services/<id>/` legen, `./scripts/generate-all.sh`. Der Worker löscht beim nächsten Start dessen
Schedule. Die alten Dockerfiles stehen in der Git-History.
