# GS Crawler System - Crawler Übersicht

## System Architektur

Die Crawler laufen als Temporal-Workflows in Worker-Containern, nach Risiko gruppiert (siehe
[MIGRATION.md](MIGRATION.md) und [HARDENING.md](HARDENING.md#temporal)). Der Code jedes Crawlers liegt in
`crawlers/<id>/`; nur `068_altstadtfest` ist ein eigener Container (`services/068_altstadtfest/`).
Maßgeblich für Takt, Gruppe und Ausgaben ist [`crawlers.yaml`](../crawlers.yaml); die Angaben unten sind eine
Beschreibung, Zeiten in UTC.

## Crawler Details

### 📰 News & Medien

#### 001_senioren - Seniorenzeitung Goslar
- **Laufzeit:** Temporal-Worker `data`
- **Cron:** `0 2 * * *` (täglich um 02:00 Uhr)
- **Aufgabe:** Crawlt die Goslar Seniorenzeitung und erstellt XML-Feed
- **Quelle:** https://www.goslar.de/leben-in-goslar/senioren/seniorenzeitung
- **Output:** `001_senioren_feed.xml`

#### 002_gz - Goslarsche Zeitung
- **Laufzeit:** Temporal-Worker `generic`
- **Cron:** `0 * * * *` (stündlich)
- **Aufgabe:** Crawlt lokale Nachrichten aus der Goslarschen Zeitung
- **Quelle:** https://www.goslarsche.de/lokales/Goslar
- **Output:** `002_goslarsche.json`, `002_goslarsche-alle.json`

#### 040_hp - Harzer Panorama
- **Laufzeit:** Temporal-Worker `media`
- **Cron:** `0 2 * * *` + `0 14 * * *` (2x täglich: 02:00 & 14:00)
- **Aufgabe:** Crawlt das Harzer Panorama Magazin
- **Quelle:** https://www.panorama-am-sonntag.de/
- **Output:** `040_hp.json`

### 🎯 Events & Aktivitäten

#### 019_was_app - WasApp Projekt-Updates
- **Laufzeit:** Config-Crawler `crawlers/019_was_app/config.yaml`, Temporal-Worker `generic`
- **Cron:** `0 * * * *` (stündlich)
- **Aufgabe:** Neuestes Projekt-Update der Goslar App (Timeline „Projektentwicklung“)
- **Quelle:** https://machmit.goslar.de/projects/01-goslar-app
- **Output:** `019_was_app.json` (neuestes Update), `019_was_app_alle.json` (alle Updates)
- **Perspektive:** als JSON-Schnittstelle direkt aus GS_MMH_WEB ausliefern statt die eigene Seite zu scrapen

#### 027_erster_freitag - Erster Freitag Events
- **Laufzeit:** eigener Workflow (`crawlers/027_erster_freitag/workflow.py`), Temporal-Worker `data`
- **Cron:** `0 9 * * *` (täglich um 09:00 Uhr)
- **Aufgabe:** Events zum "Ersten Freitag" in Goslar
- **Quelle:** https://insides.goslar-app.de/1-freitag-goslar
- **Output:** `027_erster_freitag.json`

#### 051_vhs - VHS Kurse
- **Laufzeit:** Temporal-Worker `generic`
- **Cron:** `0 9 * * *` (täglich um 09:00 Uhr)
- **Aufgabe:** Volkshochschule Kurse
- **Quelle:** https://www.vhs-goslar.de/
- **Output:** `051_vhs.json`, `051_vhs-alle.json`

#### 052_vhs_kinderuni - VHS Kinderuni
- **Laufzeit:** Temporal-Worker `generic`
- **Cron:** `0 9 * * *` (täglich um 09:00 Uhr)
- **Aufgabe:** Kinderuni-Kurse der VHS
- **Quelle:** https://www.vhs-goslar.de/
- **Output:** `052_vhs_kinderuni.json`

### 🎓 Bildung & Karriere

#### 050_tschuessschule_studium - Studium
- **Laufzeit:** Temporal-Worker `generic`
- **Cron:** `0 6 * * *` (täglich um 06:00 Uhr)
- **Aufgabe:** Studienangebote von TschüssSchule
- **Quelle:** https://tschuessschule.de/studium/
- **Output:** `050_tschuessschule_studium.json`, `050_tschuessschule_studium-alle.json`
- **Technologie:** Generic Scraper (requests + BeautifulSoup, YAML-Config)

#### 053_tschuessschule_praktikum - Praktikum
- **Laufzeit:** Temporal-Worker `generic`
- **Cron:** `0 6 * * *` (täglich um 06:00 Uhr)
- **Aufgabe:** Praktikumsangebote von TschüssSchule
- **Quelle:** https://tschuessschule.de/praktikum/
- **Output:** `053_tschuessschule_praktikum.json`, `053_tschuessschule_praktikum-alle.json`
- **Technologie:** Generic Scraper (requests + BeautifulSoup, YAML-Config)

#### 054_tschuessschule_ausbildung - Ausbildung
- **Laufzeit:** Temporal-Worker `generic`
- **Cron:** `0 6 * * *` (täglich um 06:00 Uhr)
- **Aufgabe:** Ausbildungsangebote von TschüssSchule
- **Quelle:** https://tschuessschule.de/ausbildungsberufe/
- **Output:** `054_tschuessschule_ausbildung.json`, `054_tschuessschule_ausbildung-alle.json`
- **Technologie:** Generic Scraper (requests + BeautifulSoup, YAML-Config)

### 🎨 Kultur & Veranstaltungen

#### 014_kunst_in_ar - Kunst in AR
- **Laufzeit:** Temporal-Worker `data`
- **Cron:** `0 8 * * *` (täglich um 08:00 Uhr)
- **Aufgabe:** Kunst-Events und Ausstellungen
- **Quelle:** https://kunst-in-ar.de/crawler.html
- **Output:** `014_kunst_in_ar.json`

#### 031_goslarer_geschichten - Goslarer Stadtgeschichten
- **Laufzeit:** Config-Crawler `crawlers/031_goslarer_geschichten/config.yaml`, Temporal-Worker `generic`
- **Cron:** `0 9 * * *` (täglich um 09:00 Uhr)
- **Aufgabe:** Neueste Ausgabe der Mitgliederzeitschrift „Stadtgeschichten“ des Geschichtsvereins Goslar (das frühere Forum ist offline)
- **Quelle:** https://geschichtsvereingoslar.de/Stadtgeschichten/
- **Output:** `031-goslarer_geschichten_card.json` (neueste Ausgabe), `031-goslarer_geschichten_index.json` (alle Hefte mit Download-Link)

### 🏘️ Gemeinde & Lokales

#### 041_immenrode - Immenrode
- **Laufzeit:** Temporal-Worker `generic`
- **Cron:** `0 2 * * *` + `0 14 * * *` (2x täglich: 02:00 & 14:00)
- **Aufgabe:** Neuigkeiten aus Immenrode
- **Quelle:** https://immenro.de/
- **Output:** `041_immenrode.json`

#### 042_freiwilligen - Freiwilligenagentur
- **Laufzeit:** Temporal-Worker `freiwilligen`
- **Cron:** `0 2 * * *` + `0 14 * * *` (2x täglich: 02:00 & 14:00)
- **Aufgabe:** Freiwilligenangebote der Freiwilligenagentur Goslar
- **Quelle:** https://www.freiwilligenagentur-goslar.de/
- **Output:** `042_freiwilligenagentur.json`, `042_freiwilligenagentur-alle.json`

#### 044_wiedelah - Wiedelah
- **Laufzeit:** Temporal-Worker `generic`
- **Cron:** `0 2 * * *` + `0 14 * * *` (2x täglich: 02:00 & 14:00)
- **Aufgabe:** Arbeitseinsätze und Events in Wiedelah
- **Quelle:** https://dg-wiedelah.de/category/arbeitseinsaetze/
- **Output:** `044_wiedelah.json`, `044_wiedelah_alle.json`

#### 048_jerstedt - Jerstedt
- **Laufzeit:** Temporal-Worker `generic`
- **Cron:** `0 2 * * *` + `0 14 * * *` (2x täglich: 02:00 & 14:00)
- **Aufgabe:** Stadtteilverein Jerstedt Aktivitäten
- **Quelle:** https://jerstedt.de
- **Output:** `048_jerstedt.json`

### 🚨 Sicherheit & Umwelt

#### 045_naturgefahren - Naturgefahren
- **Laufzeit:** eigener Workflow (`crawlers/045_naturgefahren/workflow.py`), Temporal-Worker `data`
- **Cron:** `*/15 * * * *` (alle 15 Minuten)
- **Aufgabe:** Wetterwarnungen und Naturgefahren für Goslar
- **Quelle:** https://www.naturgefahrenportal.de/de/alerts
- **Output:** `045_naturgefahren_de.json`
- **Technologie:** requests + BeautifulSoup

### 💧 Umwelt & Ressourcen

#### 047_bodenwasser - Bodenwasser
- **Laufzeit:** Temporal-Worker `media`
- **Cron:** `0 2 * * *` + `0 14 * * *` (2x täglich: 02:00 & 14:00)
- **Aufgabe:** Bodenwasser-Monitoring und Grafiken
- **Output:** `047_bodenwasser.json`, `047_bodenwasser.gif`

#### 035_talsperren - Talsperren
- **Laufzeit:** Temporal-Worker `media`
- **Cron:** `0 */1 * * *` (stündlich)
- **Aufgabe:** Talsperren-Füllstände der Harzwasserwerke
- **Quelle:** https://www.harzwasserwerke.de/infoservice/aktuelle-talsperrendaten/
- **Output:** `035_talsperren.json`
- **Technologie:** requests + Matplotlib

### 🏛️ Verwaltung & Service

#### 056_serviceportal - Serviceportal
- **Laufzeit:** eigener Workflow (`crawlers/056_serviceportal/workflow.py`), Temporal-Worker `html`
- **Cron:** `0 9 * * *` (täglich um 09:00 Uhr)
- **Aufgabe:** Dienste des Goslarer Serviceportals
- **Quelle:** https://service.goslar.de/home
- **Output:** `056-serviceportal.json`, `056_serviceportal_index.html`, `056_serviceportal_termin.html`, `056_serviceportal_image.png`

### 📷 Webcams

#### 032_webcams_goslar - Webcams
- **Laufzeit:** Temporal-Worker `media`
- **Cron:** `0 9 * * *` (täglich um 09:00 Uhr)
- **Aufgabe:** Webcam-Bilder aus Goslar verarbeiten und optimieren
- **Quelle:** https://webcams.goslar.de/
- **Output:** `032_webcams_goslar.json`
- **Technologie:** PIL (Python Imaging Library)

#### 033_goslar24-7 - Goslar 24/7
- **Laufzeit:** Temporal-Worker `media`
- **Scheduled:** Jede Stunde zur vollen Uhrzeit
- **Aufgabe:** Webcam Bilder speichern und ein Gif mit stündlichen Webcam Bildern für die letzten 7 Tage erstellen
- **Quelle:** https://webcams.goslar.de/
- **Output:** `033_gif_schuhhof.json`, `033_gif_gmg_marktplatz.json`
- **Technologie:** PIL (Python Imaging Library)


## Betrieb

- **Takt:** `schedule` in `crawlers.yaml`; die Worker übernehmen ihn beim Start in ihre Temporal-Schedules. Jeder
  neue Schedule läuft beim Anlegen einmal sofort.
- **Ausgabe:** jeder Crawler in `httpdocs/crawler/<id>/`, im Worker gemountet als `/app/output/<id>`.
- **Starten:** `docker compose up -d` (lokal: `./scripts/dev.sh up`).
- **Überwachen:** Temporal-UI (`http://localhost:8080`, auf dem Server per SSH-Tunnel); der Schedule
  `health-check` prüft stündlich die Frische aller Ausgaben.
- **Einen Crawler lokal testen:** `python3 scripts/test-crawler.py <id>`.
