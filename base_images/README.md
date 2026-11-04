# Base-Images und gemeinsame Dateien

Seit der Umstellung auf Temporal laufen die Crawler in den Worker-Images aus `temporal/scraper/`
(siehe [MIGRATION.md](../MIGRATION.md)). Von den früheren Base-Images ist übrig:

| Ordner | Wofür | Wie genutzt |
|---|---|---|
| `generic_scraper/` | Engine des Config-Scrapers (`scraper.py`, `config_loader.py`, `date_helpers.py`) | Wird ins Worker-Image kopiert; `requirements.txt` für lokale Tests (`scripts/test-crawler.py --config`) |
| `python_basic_crawler/` | UI-Kit (`goslar-ui.css`, `goslar-ui.js`) und `helpers.py` der eigenen Crawler-Skripte | Wird ins Worker-Image kopiert (`/app/ui-kit`, `/app/lib`) |
| `flask_monitor/` | Base-Image für Flask-Dienste | Einziges noch gebautes Base-Image, für `068_altstadtfest` |

Die früheren Dockerfiles, `scheduler.py` und Startskripte von `generic_scraper` und `python_basic_crawler`
sind entfernt; sie stehen in der Git-History.

`flask_monitor` lokal bauen: `./scripts/build-base-images-local.sh` (macht `./scripts/dev.sh setup` mit).
