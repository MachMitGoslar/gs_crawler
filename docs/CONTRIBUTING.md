# Contributing to GS Crawler

## Struktur

```
crawlers.yaml              Registry: alle Crawler mit Takt, Worker-Gruppe, Ausgaben, Optionen
crawlers/<id>/             ein Ordner pro Crawler, die Art ergibt sich aus den Dateien:
    config.yaml            Config-Crawler (Generic Scraper), Format: docs/crawler-config.md
    workflow.py            eigener Temporal-Workflow (exportiert WORKFLOW und ACTIVITIES)
    script.py              Skript, läuft unverändert in einem eigenen Prozess (+ Assets daneben)
worker/                    Temporal-Worker: main.py, runtime/ (Registry, Schedules, Health Check),
                           workflows/ (generic, script), engine/ (Generic Scraper), ui-kit/, lib/, Dockerfile
services/<id>/             Dienste außerhalb von Temporal mit eigenem Container (068_altstadtfest)
infra/                     Vorlage für compose.yaml, Temporal-Konfiguration, Dev-Webserver
scripts/                   Generieren, Testen, lokale Entwicklung
docs/                      HARDENING, MIGRATION, Crawler-Übersicht, Config-Format
compose.yaml               generiert: Temporal, UI, Worker pro Gruppe, Dienste
httpdocs/crawler/<id>/     Ausgaben (nicht im Git)
```

## Lokale Entwicklung

Voraussetzungen: Docker mit Compose v2, Python 3.13.

```bash
cp .env.example .env       # CRAWLER_UID/GID (id -u / id -g), Postgres-Passwort, Secrets eintragen
./scripts/dev.sh setup     # Ausgabeordner anlegen
./scripts/dev.sh up        # Stack bauen und starten, Temporal-UI: http://localhost:8080
./scripts/dev.sh logs crawler_worker_html
```

| Befehl | |
|---|---|
| `./scripts/dev.sh up` / `down` / `ps` / `logs [svc]` / `restart [svc]` | Stack steuern |
| `python3 scripts/test-crawler.py <id>` | Einen Crawler ohne Docker ausführen, über dieselben Activities wie der Worker |
| `python3 scripts/test-crawler.py --config` / `--custom` / `--all` | Mehrere Crawler testen |
| `./scripts/temporal-smoke-test.sh` | Frischer Stack, erster Lauf jedes Crawlers (wie die CI) |
| `./scripts/generate-all.sh` | `compose.yaml` und README-Tabellen aus `crawlers.yaml` erzeugen |

Testausgaben landen in `test_output/<id>/`.

## Einen Crawler hinzufügen

### Config-Crawler (für Listen gleich aufgebauter Elemente)

```bash
./scripts/add-crawler.sh     # legt crawlers/<id>/config.yaml an und gibt den Registry-Eintrag aus
```

Format und Optionen (Selektoren, `sort`, `from_page`, `:scope`, `retry`): [crawler-config.md](crawler-config.md).
Das Schema steht in `worker/engine/models.py`; unbekannte Schlüssel und falsche Werte lehnt schon
`python3 scripts/test-crawler.py <id>` ab.

### Skript-Crawler (für alles andere)

1. `crawlers/<id>/script.py` anlegen, dazu Vorlagen und Bilder, die es braucht.
2. Ausgaben nach `os.environ["OUTPUT_DIR"]` schreiben (öffentlich unter `/crawler/<id>/`). Verfügbar sind
   `requests`, `bs4`, `lxml`; im Worker `media` zusätzlich Pillow.
3. Eintrag in `crawlers.yaml`: `schedule`, `expected_files` (`<id>/<datei>`), `runtime: temporal` und eine
   `worker`-Gruppe passend zum Risiko (siehe [HARDENING.md](HARDENING.md#temporal)). Optional `assets`,
   `env` und `secrets` (nur Namen; die Werte stehen in `.env`).
4. `./scripts/generate-all.sh`, dann `python3 scripts/test-crawler.py <id>`.

### Eigener Workflow (Ziel für alle Skript-Crawler)

Ein eigener Workflow (`workflow.py` + `activities.py` + `__init__.py` mit `WORKFLOW` und `ACTIVITIES`) zerlegt den
Lauf in Schritte, die Temporal einzeln wiederholt und in der UI zeigt. Das Muster ist immer
**fetch → parse → write → finish**; nur `parse` schreibt jeder Crawler selbst, der Rest kommt aus den gemeinsamen
Activities (`worker/activities/`) über die Helfer in `worker/workflows/steps.py`:

| Schritt | Aufruf | Was es tut |
|---|---|---|
| fetch | `steps.fetch_text(Fetch(url))`, `steps.fetch_json(...)` | HTTP mit Timeout; 4xx sofort rot, 5xx/429/Timeouts mit Retry; Secrets nur per Name (`secret_params`) |
| parse | `workflow.execute_activity(parse, data, **steps.PARSE)` | crawlerspezifisch: Daten → `{dateiname: JSON}` |
| write | `steps.write(Outputs(ctx.crawler_id, json_files=...))` | atomar, nur im eigenen Ordner |
| cleanup | `steps.cleanup(ctx, "073_busflotte_*.json", keep=...)` | verwaiste Detaildateien entfernen |
| finish | `steps.finish(ctx, started, ui_kit=False)` | Assets aus `crawlers.yaml` kopieren, erwartete Dateien prüfen |

Vorlagen:

| Crawler | Muster |
|---|---|
| `073_busflotte` | JSON-API → viele Dateien, verwaiste Details aufräumen |
| `045_naturgefahren` | große Rohdaten in einer eigenen Activity reduzieren, optionaler Fallback |
| `027_erster_freitag` | HTML-Seite, Standard-Eintrag wenn die Quelle ausfällt |
| `056_serviceportal`, `060_defi_kataster` | feste Card (`steps.stamp`) + statische Dateien als `assets` |
| `004_zufaellig-nix-vor`, `046_bio_stadt_goslar` | HTML-Seiten aus Vorlagen mit `render_template` (JSON sicher eingebettet, Text escaped) |
| `080_bereitschaftsdienste` | mehrere Quellen, je eine Activity mit eigenem Cache als Rückfall |
| `072_karriere` | Daten > 2 MB: Abrufen bis Schreiben in einer Activity, nur `finish` als gemeinsamer Schritt |
| `032_webcams_goslar`, `047_bodenwasser` | Bilder laden, dekodieren und als GIF schreiben (`write_binary`) in einer Activity; Bilder nie durch die History |
| `033_goslar24-7` | Zustand über Läufe hinweg (SQLite in `DATA_ROOT`, Volume nur im Worker `media`): aufnehmen → rendern |
| `042_freiwilligen` | API-Key nur per Name: `Fetch(secret_params={"accessKey": "FREIWILLIGEN_AGENTUR_API_KEY"})` |
| `070_wochenmarkt` | OAuth: Token und Abruf in einer Activity (`secret_form`), Fallback-Card bei Ausfall, Lauf trotzdem rot |
Der Workflow bekommt einen `CrawlerContext` (ID, erwartete Dateien, Assets, Secret-Namen) aus `crawlers.yaml`.
Zwischen den Schritten gehen Dataclasses oder Pydantic-Modelle mit festen Typen (Worker und Tests nutzen
`pydantic_data_converter`). Eine eigene Activity darf nicht heißen wie eine gemeinsame (`fetch_text`,
`write_outputs`, …); der Worker bricht sonst beim Start mit dem Namen des Crawlers ab.
Daten zwischen den Schritten laufen durch die Temporal-History (max. 2 MB); große Rohdaten daher in einer
eigenen Activity laden und reduzieren (`activities.http.get`).
Workflow-Code läuft in Temporals Sandbox und muss deterministisch sein: kein Netzwerk, keine Dateien, kein
`datetime.now()`/`random` (stattdessen `workflow.now()`/`workflow.random()`); alle I/O gehört in Activities.
Der Ordner wird als `crawlers.c_<id>` importiert, weil `001_…` kein gültiger Modulname ist
(`worker/runtime/crawler_import.py`).

## Monitoring

Gatus (lokal http://localhost:8081) zeigt pro Crawler zwei Karten, gruppiert nach seiner Kategorie:

- **`<id>`**: Jeder Lauf meldet sich per Push, `up` mit Laufzeit oder `down` mit Fehlertyp und Meldung,
  sobald Temporal endgültig aufgibt. Bleibt ein Lauf ganz aus, wird die Karte rot, sobald seit dem letzten
  Push mehr als das Heartbeat-Intervall vergangen ist (längste Lücke im `schedule` plus 90 min). Gatus prüft
  das aber nur einmal pro Intervall, gezählt ab seinem Start: Ein ausgebliebener Lauf fällt nach einem bis
  zwei Intervallen auf, bei wöchentlichen Crawlern also erst nach bis zu zwei Wochen.
- **`<id> · Ausgabe`**: Gatus ruft alle 10 min die Hauptausgabe unter `settings.monitoring.public_base_url`
  ab (erste `expected_files`-Datei außerhalb von `ui-kit/`).

Dazu kommt die Gruppe Infrastruktur (Temporal, Temporal-UI, Webserver mit Zertifikat).

- Die Crawler-Endpoints erzeugt `./scripts/generate-all.sh` in `infra/gatus/configs/crawler.yaml`; die Datei
  nie von Hand ändern. Gatus ordnet einen Push nur über den Schlüssel aus Gruppe und Name zu: Wer dort einen
  Namen oder eine Gruppe ändert, ohne dass der Worker es weiß, bekommt für jeden Push ein 404, und die
  Heartbeats werden rot. Namen und Gruppen kommen aus `crawlers.yaml`:
  `settings.monitoring.name_prefix` (z. B. „GS-Crawler: “) und `categories.<key>.monitor_group`
  (sonst der Name der Kategorie).
- `monitor: false` in `crawlers.yaml` nimmt einen Crawler aus dem Monitoring.
- Der Push läuft als Activity `push_status` am Ende des Laufs (Interceptor in `worker/workflows/monitor.py`);
  ein nicht erreichbares Gatus macht keinen Crawler rot.
- **Alarm-Mails**: `GATUS_SMTP_*` und `GATUS_ALERT_TO` in `.env` (siehe `.env.example`). Ohne
  `GATUS_SMTP_HOST` zeigt Gatus nur den Status; im Log steht dann `Ignoring provider=email`.
  Ein fehlgeschlagener Lauf alarmiert sofort, eine nicht erreichbare Ausgabe nach drei Fehlversuchen,
  jeweils mit Entwarnung.
- **Aussehen**: `infra/gatus/gs-theme.css` überträgt das Design-System der Goslar App auf Gatus; die Favicons
  sind das gekrönte G. Ankündigungen über der Liste: `settings.monitoring.announcements` in `crawlers.yaml`.
- Kategorienamen mit Umlauten erscheinen in Gatus umschrieben („Mobilitaet“): Gatus v5.38 findet beim Push
  keine Schlüssel mit Nicht-ASCII-Zeichen.

## Fehlersuche

- **Ein Lauf ist rot:** in der Temporal-UI öffnen; die Fehlermeldung nennt Crawler und Grund
  (z. B. `NoEntries`, `OutputMissing`, `HttpClientError`).
- **Änderung wirkt nicht:** Skripte und Worker-Code stecken im Image, Takt und Optionen liest der Worker beim
  Start: `docker compose up -d --build crawler_worker_<gruppe>`. Config-YAMLs wirken ohne Neustart.
- **`compose up` bricht ab:** meist fehlt ein Wert in `.env` (die Meldung nennt ihn) oder ein Ausgabeordner
  (`./scripts/init-output-dirs.sh`).

## Pull Requests

- Branch von `main`, Commits im Stil `feat:`, `fix:`, `chore:`.
- Die CI testet geänderte Crawler einzeln und bei Änderungen an Worker, Registry oder Infrastruktur den ganzen Stack.
