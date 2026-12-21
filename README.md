[![Docker Build and Container Health Test](https://github.com/MachMitGoslar/gs_crawler/actions/workflows/docker-build-test.yml/badge.svg)](https://github.com/MachMitGoslar/gs_crawler/actions/workflows/docker-build-test.yml)

# GS Crawler System

Das GS Crawler System crawlt automatisiert Websites und Datenquellen der Region Goslar und stellt sie als JSON-Dateien zur Verfügung. Die Crawler laufen als [Temporal](https://temporal.io)-Workflows: Schedules geben den Takt vor, Temporal übernimmt Retries und zeigt jeden Lauf in der UI. Ausgeführt werden sie von wenigen gehärteten Worker-Containern, nach Risiko gruppiert (siehe [docs/HARDENING.md](docs/HARDENING.md)).

## Quick Start

```bash
# Local development
./scripts/dev.sh setup    # First-time setup
./scripts/dev.sh up       # Start Temporal stack and 068
./scripts/dev.sh logs     # View logs

# Temporal UI: http://localhost:8080
```

## Crawler Registry

All crawlers are defined in [`crawlers.yaml`](crawlers.yaml) - the single source of truth.

To add/modify a crawler:
1. Edit `crawlers.yaml`
2. Run `./scripts/generate-all.sh`
3. Commit the changes

<!-- CRAWLER_TABLE_START -->
**Total Crawlers:** 42 (22 custom containers, 20 config-driven)

### Nachrichten & Medien
_Local news sources and media outlets_

| ID | Name | Type | Schedule | Output Files |
|:---|:-----|:-----|:---------|:-------------|
| 001_senioren | Seniorenzeitung Goslar | XML Feed | Täglich 02:00 | `001_senioren/001_senioren_feed.xml` |
| 002_gz | Goslarsche Zeitung | News Crawler | Stündlich | `002_gz/002_goslarsche.json, 002_gz/002_goslarsc...` |
| 040_hp | Harzer Panorama | News Crawler | 2x täglich (02:00, 14:00) | `040_hp/040_hp.json` |

### Events
_Event calendars and activities_

| ID | Name | Type | Schedule | Output Files |
|:---|:-----|:-----|:---------|:-------------|
| 004_zufaellig-nix-vor | Zufällig nix vor? | Suggestion Feed | Täglich 07:00 | `004_zufaellig-nix-vor/ui-kit/goslar-ui.css, 004...` |
| 014_kunst_in_ar | Kunst in AR | Event Crawler | Täglich 08:00 | `014_kunst_in_ar/017-kunst-in-ar-single.json` |
| 019_was_app | WasApp Community | Community Feed | Stündlich | `019_was_app/019_was_app.json, 019_was_app/019_w...` |
| 027_erster_freitag | Erster Freitag Events | Event Crawler | Täglich 09:00 | `027_erster_freitag/027-erster-freitag.json` |
| 055_kulturkraftwerk | Kulturkraftwerk HarzEnergie | Event Crawler | Täglich 09:00 | `055_kulturkraftwerk/055_kulturkraftwerk.json, 0...` |
| 070_wochenmarkt | Wochenmarkt Goslar | Market Crawler | Alle 2 Stunden | `070_wochenmarkt/070_wochenmarkt_card.json, 070_...` |

### Vor Ort
_Village and neighborhood news_

| ID | Name | Type | Schedule | Output Files |
|:---|:-----|:-----|:---------|:-------------|
| 041_immenrode | Immenrode News | Local News | 2x täglich (02:00, 14:00) | `041_immenrode/041_immenrode.json` |
| 086_liebenburg | Liebenburg aktuelle Mitteilungen | Local News | Täglich 09:00 | `086_liebenburg/086_liebenburg.json, 086_liebenb...` |
| 087_langelsheim | Langelsheim aktuelle Mitteilungen | Local News | Täglich 09:00 | `087_langelsheim/087_langelsheim.json, 087_lange...` |
| 088_braunlage | Braunlage Mitteilungen | Local News | Täglich 09:00 | `088_braunlage/088_braunlage.json, 088_braunlage...` |
| 089_seesen | Seesen Mitteilungen | Local News | Täglich 09:00 | `089_seesen/089_seesen.json, 089_seesen/089_sees...` |
| 090_bad_harzburg | Bad Harzburg aktuelle Mitteilungen | Local News | Täglich 09:00 | `090_bad_harzburg/090_bad_harzburg.json, 090_bad...` |
| 057_cvd | CVD Goslar Nachrichten | Local News | Täglich 09:00 | `057_cvd/057_cvd.json, 057_cvd/057_cvd_alle.json` |
| 059_bbs | BBS Goslar-Bassgeige Beiträge | Local News | Täglich 09:00 | `059_bbs/059_bbs.json, 059_bbs/059_bbs_alle.json` |
| 092_lewerdaele | Lewer-Daele Veranstaltungen | Community Events | Täglich 09:00 | `092_lewerdaele/092_lewerdaele.json, 092_lewerda...` |
| 106_ratsgymnasium | Ratsgymnasium Goslar Beiträge | Local News | Täglich 09:00 | `106_ratsgymnasium/106_ratsgymnasium.json, 106_r...` |
| 044_wiedelah | Wiedelah Events | Community Events | 2x täglich (02:00, 14:00) | `044_wiedelah/044-wiedelah.json, 044_wiedelah/04...` |
| 048_jerstedt | Jerstedt News _(pausiert)_ | Local News | - | `048_jerstedt/048_jerstedt.json` |

### Community & Ehrenamt
_Community organizations and volunteer opportunities_

| ID | Name | Type | Schedule | Output Files |
|:---|:-----|:-----|:---------|:-------------|
| 031_goslarer_geschichten | Goslarer Stadtgeschichten | Magazine Feed | Täglich 09:00 | `031_goslarer_geschichten/031-goslarer_geschicht...` |
| 042_freiwilligen | Freiwilligenagentur | Volunteer Portal | 2x täglich (02:00, 14:00) | `042_freiwilligen/ui-kit/goslar-ui.css, 042_frei...` |

### Umwelt
_Weather, water, and environmental data_

| ID | Name | Type | Schedule | Output Files |
|:---|:-----|:-----|:---------|:-------------|
| 035_talsperren | Talsperren Daten _(pausiert)_ | Umwelt Monitor | - | `035_talsperren/035-talsperren_alle.json, 035_ta...` |
| 045_naturgefahren | Naturgefahren Monitor | Weather Alert | Alle 15 Minuten | `045_naturgefahren/045_naturgefahren_de.json` |
| 046_bio_stadt_goslar | Biostadt Goslar | Info & Einkaufsführer | 2x täglich (02:00, 14:00) | `046_bio_stadt_goslar/ui-kit/goslar-ui.css, 046_...` |
| 047_bodenwasser | Bodenwasser Monitor | Umwelt Monitor | 2x täglich (02:00, 14:00) | `047_bodenwasser/047_bodenwasser.json, 047_boden...` |

### Bildung, Ausbildung & Fortbildung
_Schools, courses, and educational opportunities_

| ID | Name | Type | Schedule | Output Files |
|:---|:-----|:-----|:---------|:-------------|
| 050_tschuessschule_studium | TschüssSchule Studium | Education Portal | Täglich 06:00 | `050_tschuessschule_studium/050-tschuessschule-s...` |
| 051_vhs | VHS Kurse | Education Portal | Täglich 09:00 | `051_vhs/051_vhs.json, 051_vhs/051_vhs-alle.json` |
| 052_vhs_kinderuni | VHS Kinderuni | Education Portal | Täglich 09:00 | `052_vhs_kinderuni/052_vhs_kinderuni.json, 052_v...` |
| 053_tschuessschule_praktikum | TschüssSchule Praktikum | Education Portal | Täglich 06:00 | `053_tschuessschule_praktikum/053-tschuessschule...` |
| 054_tschuessschule_ausbildung | TschüssSchule Ausbildung | Education Portal | Täglich 06:00 | `054_tschuessschule_ausbildung/054-tschuessschul...` |

### Verkehr
_ÖPNV, Fuhrparks und Verkehrsdaten_

| ID | Name | Type | Schedule | Output Files |
|:---|:-----|:-----|:---------|:-------------|
| 073_busflotte | Busflotte Stadtbus Goslar | Fleet Data | Wöchentlich Montag 04:00 | `073_busflotte/073_busflotte_card.json, 073_busf...` |

### Spezial
_Unique data sources requiring custom processing_

| ID | Name | Type | Schedule | Output Files |
|:---|:-----|:-----|:---------|:-------------|
| 032_webcams_goslar | Webcams Goslar | Webcam Processor | Täglich 09:00 | `032_webcams_goslar/032_webcams_goslar.json, 032...` |
| 033_goslar24-7 | Goslar24-7 Webcams | Webcam Processor | Stündlich | `033_goslar24-7/033_gif_schuhhof.json, 033_gosla...` |
| 056_serviceportal | Serviceportal Goslar | Service Portal | Täglich 09:00 | `056_serviceportal/ui-kit/goslar-ui.css, 056_ser...` |
| 060_defi_kataster | Defibrillatoren Kataster | Defi Locations | Täglich 06:00 | `060_defi_kataster/ui-kit/goslar-ui.css, 060_def...` |
| 080_bereitschaftsdienste | Bereitschaftsdienste Goslar | Emergency Services | Alle 15 Minuten (API nur nach Endzeit) | `080_bereitschaftsdienste/ui-kit/goslar-ui.css, ...` |
| 107_fundsachen | Fundbüro Goslar | Service Portal | Alle 2 Stunden | `107_fundsachen/107_fundsachen.json, 107_fundsac...` |

### Sport
_Sportvereine: Spiele, Kader und Nachrichten_

| ID | Name | Type | Schedule | Output Files |
|:---|:-----|:-----|:---------|:-------------|
| 108_gsc08 | Goslarer SC 08 – 1. Herren | Club Website (ClubShare) | 2x täglich (04:00, 16:00) | `108_gsc08/108_gsc08.json, 108_gsc08/108_gsc08_s...` |

### API Services
_API endpoints and services_

| ID | Name | Type | Schedule | Output Files |
|:---|:-----|:-----|:---------|:-------------|
| 068_altstadtfest | Altstadtfest Goslar | API Endpoint | API Endpoint | `-` |
| 072_karriere | Karriere Goslar | Job Portal | Stündlich | `072_karriere/ui-kit/goslar-ui.css, 072_karriere...` |

<!-- CRAWLER_TABLE_END -->

## Architecture

```
crawlers.yaml              <- Single source of truth
     |
     +-> Temporal workers  <- Read schedule, enabled, group and options at start (mounted)
     +-> compose.yaml      <- Generated from infra/compose.template.yaml (workers per group, services)
     +-> README.md tables  <- Generated via ./scripts/generate-readme.py
```

### Implementation Types

| Type | Location | Description |
|:-----|:---------|:------------|
| **config** | `crawlers/<id>/config.yaml` | YAML config for the generic scraper (worker `generic`) |
| **custom** | `crawlers/<id>/script.py` | Own Python script, runs unchanged in the worker of its group |
| **custom** | `crawlers/<id>/workflow.py` | Own Temporal workflow with its own activities |

`runtime: temporal` and `worker: <group>` in `crawlers.yaml` decide where a crawler runs. Worker groups
(`settings.temporal_workers`): `generic`, `data`, `html`, `media` and one worker per secret (`freiwilligen`,
`wochenmarkt`). Each worker only sees the output folders and secrets of its own crawlers.

## Development

See [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) for the folder structure, adding crawlers and debugging.

### Key Commands

```bash
./scripts/dev.sh setup        # Output folders, base image of 068
./scripts/dev.sh up           # Start Temporal stack and 068
./scripts/dev.sh down         # Stop all containers
./scripts/dev.sh logs         # Follow logs
./scripts/dev.sh test         # Run scraper tests

./scripts/generate-all.sh     # Regenerate compose files and README
python3 scripts/test-crawler.py <id>   # Run one crawler locally (same activity as the worker)
./scripts/temporal-smoke-test.sh      # Fresh stack, first run of every crawler
```

### Ports

| Port | Service |
|:-----|:--------|
| 8080 | Temporal UI (127.0.0.1 only, on the server via SSH tunnel) |
| 7233 | Temporal API (127.0.0.1 only) |
| 5016 | Altstadtfest API |

## Output

Every crawler writes to its own folder `httpdocs/crawler/<id>/` (mounted as `/app/output/<id>` in the worker of its group, public at `/crawler/<id>/`). Create the folders with `./scripts/init-output-dirs.sh` before `docker compose up`; `scripts/dev.sh` does this automatically. See [docs/HARDENING.md](docs/HARDENING.md).

## CI/CD

- **Build Test (PR):** config crawlers directly, plus a smoke test of the Temporal stack (`scripts/temporal-smoke-test.sh`)
- **Deploy (main):** builds and pushes the worker images (`gs_crawler_temporal_worker`, `..._media`) and the remaining containers
- **Daily Health Check:** starts the Temporal stack and checks the first run of every crawler
- **In production:** the schedule `health-check` checks hourly that all outputs are fresh; a red run lists the stale files

---

**Configuration:** [`crawlers.yaml`](crawlers.yaml)
**Docs:** [CONTRIBUTING](docs/CONTRIBUTING.md) · [MIGRATION](docs/MIGRATION.md) · [HARDENING](docs/HARDENING.md) · [Crawler-Übersicht](docs/crawlers.md) · [Config-Format](docs/crawler-config.md)
