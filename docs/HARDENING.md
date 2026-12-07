# Härtung der Crawler und neue Routen

Dieses Dokument beschreibt die Sicherheitsmaßnahmen rund um die Crawler (Auslöser: CVE-2026-111497
im Brotli-Decoder), das Deployment auf dem Server und die **geänderten öffentlichen URLs**.

Seit der Umstellung auf Temporal laufen die Crawler nicht mehr als ein Container pro Crawler, sondern als
Workflows in wenigen Worker-Containern. Die Regeln unten gelten für diese Worker genauso; was Temporal
zusätzlich verlangt, steht unter [Temporal](#temporal).

## Was sich geändert hat

| Maßnahme | Wirkung |
|---|---|
| Kein Browser mehr (`035_talsperren` nutzt `requests`, Selenium-/Firefox-Image entfernt) | Kein Rendering fremder Inhalte im Container, kein Brotli-Decoder auf dem Netzwerkpfad |
| Temporal-Schedules statt cron (in UTC) | Kein Root, kein `cron`/`rsyslog` im Image, Retries und jeder Lauf sichtbar in der Temporal-UI |
| Container laufen als Hosting-User (`user: CRAWLER_UID:CRAWLER_GID`) | Dateien gehören dem Hosting-User, kein root-eigener Müll im Docroot |
| `read_only: true`, `cap_drop: ALL`, `no-new-privileges`, `tmpfs` für `/tmp` | Ein kompromittierter Prozess kann nichts dauerhaft ablegen und keine Rechte erweitern |
| Worker nach Risiko gruppiert, jeder sieht nur die Ordner `httpdocs/crawler/<id>` seiner Crawler | Ein kompromittierter Crawler erreicht nur die Ausgaben seiner Gruppe (siehe [Temporal](#temporal)) |
| Bind-Mounts mit `create_host_path: false` | Fehlende Ordner brechen `compose up` ab, statt als root angelegt zu werden |
| Health Check (`health_worker`) liest `httpdocs/crawler` nur lesend | Prüft stündlich, ob alle Ausgaben frisch sind; ersetzt den Health Monitor, kein offener Port mehr |
| Kein Brotli-Decoder im Worker-Image | Der Build bricht ab, wenn eine Abhängigkeit `brotli`/`brotlicffi` nachzieht; `curl` (zog `libbrotli`) entfernt |

## Deployment auf dem Server

Einmalig, als **Hosting-User** (nicht als root):

```bash
id -u && id -g                          # UID/GID des Hosting-Users
# CRAWLER_UID und CRAWLER_GID in die vorhandene .env eintragen (Vorlage: .env.example)
./scripts/init-output-dirs.sh           # legt httpdocs/crawler/<id> an
```

Danach wie gewohnt:

```bash
docker compose pull && docker compose up -d --remove-orphans
```

Hinweise:
- Vor der einmaligen Initialisierung oben müssen bestehende Crawler-Container gestoppt werden.
  `httpdocs/crawler` einschließlich aller vorhandenen Unterordner und Dateien muss dem Hosting-User gehören.
  Bisher root-eigene Ausgaben muss ein Administrator umstellen, z. B. mit
  `sudo chown -R "$(id -u):$(id -g)" httpdocs/crawler`, ausgeführt aus der Shell des Hosting-Users.
  Erst danach `init-output-dirs.sh` ausführen und die gehärteten Container starten.
- Alte Dateien im Wurzelverzeichnis (flache Pfade) werden nicht mehr geschrieben und können nach der Umstellung entfernt werden.
- Die SQLite-Datenbank von `033_goslar24-7` liegt im Volume `gs_033_data` des Temporal-Stacks (nur im Worker `media`).
  Der Verlauf aus dem alten Container wird nicht übernommen, die GIFs füllen sich innerhalb weniger Stunden wieder.
- Zeiten gelten in UTC (wie vorher bei cron). Der Takt steht pro Crawler als `schedule` in `crawlers.yaml`;
  die Worker übernehmen ihn bei jedem Start in ihre Temporal-Schedules.
- `.env` braucht zusätzlich `POSTGRES_USER`/`POSTGRES_PASSWORD` und die Secrets der Crawler (Vorlage: `.env.example`);
  fehlt eines, bricht `compose up` ab.
- Läuft Docker rootless oder mit Podman, entfällt das Mapping der UID, `CRAWLER_UID` muss dann zum Container-User passen.

## nginx in Plesk (zweite Schicht)

Unter *Apache & nginx-Einstellungen → Zusätzliche nginx-Anweisungen* eintragen. Annahme: nginx liefert die
statischen Dateien direkt aus (in Plesk: "Statische Dateien direkt von nginx bereitstellen"). Nach dem Eintragen testen.

```nginx
# Aus /crawler/ nur Daten und statische Assets ausliefern, nichts Ausführbares (.php, .htaccess, ...)
location ^~ /crawler/ {
    location ~* ^/crawler/.+\.(json|xml|png|jpe?g|gif|svg|webp|ico|css|js|html|woff2?)$ {
        add_header X-Content-Type-Options "nosniff" always;
    }
    location ~* ^/crawler/ {
        # alle anderen Dateitypen sperren
        if ($uri !~* \.(json|xml|png|jpe?g|gif|svg|webp|ico|css|js|html|woff2?)$) { return 403; }
    }
}

# Reine Daten brauchen keinerlei Aktivinhalt: JSON/XML mit restriktiver CSP ausliefern
location ~* ^/crawler/.+\.(json|xml)$ {
    add_header X-Content-Type-Options "nosniff" always;
    add_header Content-Security-Policy "default-src 'none'" always;
}
```

Offen: Eine CSP für die HTML-Seiten (`*_index.html` usw.) ist noch nicht festgelegt, weil sie Skripte und Bilder von
mehreren Hosts laden können. Empfehlung: zuerst im Report-Only-Modus testen.

## Neue Routen

Jeder Crawler liegt jetzt unter `/crawler/<id>/`. Dateinamen bleiben gleich, nur der Ordner kommt dazu. Die
Alt-Pfade werden nicht mehr beschrieben; Konsumenten (Apps, Verlinkungen) müssen auf die neuen Pfade umgestellt werden.
Die URLs **innerhalb** der erzeugten JSON-Dateien (`image_url`, `call_to_action_url`) zeigen bereits auf die neuen Pfade.

Der Health Monitor ist entfallen; `/crawler/000_health_monitor/000-health-status.json` wird nicht mehr geschrieben
und kann entfernt werden. 031 schreibt jetzt `031-goslarer_geschichten_card.json` und `..._index.json`
statt `031-goslarer_geschichten.json`; 019 zusätzlich `019_was_app_alle.json`.

Der Crawler `060_defi_kataster` liegt jetzt unter `/crawler/060_defi_kataster/` (vorher `/crawler/defi-kataster/` und
als Kopie unter `/crawler/060_defi_kataster/`), `070_wochenmarkt` unter `/crawler/070_wochenmarkt/` (vorher `wochenmaerkte/`),
`073_busflotte` unter `/crawler/073_busflotte/` (vorher `busflotte/`).

| Crawler | Alt | Neu |
|---|---|---|
| `001_senioren` | `/crawler/001_senioren_feed.xml` | `/crawler/001_senioren/001_senioren_feed.xml` |
| `002_gz` | `/crawler/002_goslarsche.json` | `/crawler/002_gz/002_goslarsche.json` |
| `002_gz` | `/crawler/002_goslarsche-alle.json` | `/crawler/002_gz/002_goslarsche-alle.json` |
| `040_hp` | `/crawler/040_hp.json` | `/crawler/040_hp/040_hp.json` |
| `004_zufaellig-nix-vor` | `/crawler/ui-kit/goslar-ui.css` | `/crawler/004_zufaellig-nix-vor/ui-kit/goslar-ui.css` |
| `004_zufaellig-nix-vor` | `/crawler/ui-kit/goslar-ui.js` | `/crawler/004_zufaellig-nix-vor/ui-kit/goslar-ui.js` |
| `004_zufaellig-nix-vor` | `/crawler/004_zufaellig-nix-vor.json` | `/crawler/004_zufaellig-nix-vor/004_zufaellig-nix-vor.json` |
| `004_zufaellig-nix-vor` | `/crawler/004_zufaellig-nix-vor-alle.json` | `/crawler/004_zufaellig-nix-vor/004_zufaellig-nix-vor-alle.json` |
| `004_zufaellig-nix-vor` | `/crawler/004_zufaellig-nix-vor.html` | `/crawler/004_zufaellig-nix-vor/004_zufaellig-nix-vor.html` |
| `004_zufaellig-nix-vor` | `/crawler/004_zufaellig-nix-vor-alle.html` | `/crawler/004_zufaellig-nix-vor/004_zufaellig-nix-vor-alle.html` |
| `014_kunst_in_ar` | `/crawler/017-kunst-in-ar-single.json` | `/crawler/014_kunst_in_ar/017-kunst-in-ar-single.json` |
| `019_was_app` | `/crawler/019_was_app.json` | `/crawler/019_was_app/019_was_app.json` |
| `027_erster_freitag` | `/crawler/027-erster-freitag.json` | `/crawler/027_erster_freitag/027-erster-freitag.json` |
| `041_immenrode` | `/crawler/041_immenrode.json` | `/crawler/041_immenrode/041_immenrode.json` |
| `044_wiedelah` | `/crawler/044-wiedelah.json` | `/crawler/044_wiedelah/044-wiedelah.json` |
| `044_wiedelah` | `/crawler/044-wiedelah_alle.json` | `/crawler/044_wiedelah/044-wiedelah_alle.json` |
| `048_jerstedt` | `/crawler/048_jerstedt.json` | `/crawler/048_jerstedt/048_jerstedt.json` |
| `031_goslarer_geschichten` | `/crawler/031-goslarer_geschichten.json` | `/crawler/031_goslarer_geschichten/031-goslarer_geschichten.json` |
| `042_freiwilligen` | `/crawler/ui-kit/goslar-ui.css` | `/crawler/042_freiwilligen/ui-kit/goslar-ui.css` |
| `042_freiwilligen` | `/crawler/ui-kit/goslar-ui.js` | `/crawler/042_freiwilligen/ui-kit/goslar-ui.js` |
| `042_freiwilligen` | `/crawler/042-freiwilligenagentur.json` | `/crawler/042_freiwilligen/042-freiwilligenagentur.json` |
| `042_freiwilligen` | `/crawler/042-freiwilligenagentur-alle.json` | `/crawler/042_freiwilligen/042-freiwilligenagentur-alle.json` |
| `042_freiwilligen` | `/crawler/042_freiwilligenagentur_index.html` | `/crawler/042_freiwilligen/042_freiwilligenagentur_index.html` |
| `042_freiwilligen` | `/crawler/042_freiwilligenagentur_detail.html` | `/crawler/042_freiwilligen/042_freiwilligenagentur_detail.html` |
| `035_talsperren` | `/crawler/035-talsperren_alle.json` | `/crawler/035_talsperren/035-talsperren_alle.json` |
| `035_talsperren` | `/crawler/035-talsperren_index.json` | `/crawler/035_talsperren/035-talsperren_index.json` |
| `045_naturgefahren` | `/crawler/045_naturgefahren/045_naturgefahren_de.json` | `/crawler/045_naturgefahren/045_naturgefahren_de.json` |
| `046_bio_stadt_goslar` | `/crawler/046_bio_stadt_goslar/ui-kit/goslar-ui.css` | `/crawler/046_bio_stadt_goslar/ui-kit/goslar-ui.css` |
| `046_bio_stadt_goslar` | `/crawler/046_bio_stadt_goslar/ui-kit/goslar-ui.js` | `/crawler/046_bio_stadt_goslar/ui-kit/goslar-ui.js` |
| `046_bio_stadt_goslar` | `/crawler/046_bio_stadt_goslar/046_bio_stadt_goslar_card.json` | `/crawler/046_bio_stadt_goslar/046_bio_stadt_goslar_card.json` |
| `046_bio_stadt_goslar` | `/crawler/046_bio_stadt_goslar/046_bio_stadt_goslar_alle.json` | `/crawler/046_bio_stadt_goslar/046_bio_stadt_goslar_alle.json` |
| `046_bio_stadt_goslar` | `/crawler/046_bio_stadt_goslar/046_bio_stadt_goslar_standorte.json` | `/crawler/046_bio_stadt_goslar/046_bio_stadt_goslar_standorte.json` |
| `046_bio_stadt_goslar` | `/crawler/046_bio_stadt_goslar/046_bio_stadt_goslar_index.html` | `/crawler/046_bio_stadt_goslar/046_bio_stadt_goslar_index.html` |
| `046_bio_stadt_goslar` | `/crawler/046_bio_stadt_goslar/046_bio_stadt_goslar_detail.html` | `/crawler/046_bio_stadt_goslar/046_bio_stadt_goslar_detail.html` |
| `047_bodenwasser` | `/crawler/047_bodenwasser.json` | `/crawler/047_bodenwasser/047_bodenwasser.json` |
| `047_bodenwasser` | `/crawler/047_bodenwasser.gif` | `/crawler/047_bodenwasser/047_bodenwasser.gif` |
| `050_tschuessschule_studium` | `/crawler/050-tschuessschule-studium.json` | `/crawler/050_tschuessschule_studium/050-tschuessschule-studium.json` |
| `050_tschuessschule_studium` | `/crawler/050-tschuessschule-studium-alle.json` | `/crawler/050_tschuessschule_studium/050-tschuessschule-studium-alle.json` |
| `051_vhs` | `/crawler/051_vhs.json` | `/crawler/051_vhs/051_vhs.json` |
| `051_vhs` | `/crawler/051_vhs-alle.json` | `/crawler/051_vhs/051_vhs-alle.json` |
| `052_vhs_kinderuni` | `/crawler/052_vhs_kinderuni.json` | `/crawler/052_vhs_kinderuni/052_vhs_kinderuni.json` |
| `052_vhs_kinderuni` | `/crawler/052_vhs_kinderuni_alle.json` | `/crawler/052_vhs_kinderuni/052_vhs_kinderuni_alle.json` |
| `053_tschuessschule_praktikum` | `/crawler/053-tschuessschule-praktikum.json` | `/crawler/053_tschuessschule_praktikum/053-tschuessschule-praktikum.json` |
| `053_tschuessschule_praktikum` | `/crawler/053-tschuessschule-praktikum-alle.json` | `/crawler/053_tschuessschule_praktikum/053-tschuessschule-praktikum-alle.json` |
| `054_tschuessschule_ausbildung` | `/crawler/054-tschuessschule-ausbildung.json` | `/crawler/054_tschuessschule_ausbildung/054-tschuessschule-ausbildung.json` |
| `054_tschuessschule_ausbildung` | `/crawler/054-tschuessschule-ausbildung-alle.json` | `/crawler/054_tschuessschule_ausbildung/054-tschuessschule-ausbildung-alle.json` |
| `032_webcams_goslar` | `/crawler/032_webcams_goslar.json` | `/crawler/032_webcams_goslar/032_webcams_goslar.json` |
| `032_webcams_goslar` | `/crawler/032_webcams.gif` | `/crawler/032_webcams_goslar/032_webcams.gif` |
| `033_goslar24-7` | `/crawler/033_gif_schuhhof.json` | `/crawler/033_goslar24-7/033_gif_schuhhof.json` |
| `033_goslar24-7` | `/crawler/033_gif_schuhhof.gif` | `/crawler/033_goslar24-7/033_gif_schuhhof.gif` |
| `033_goslar24-7` | `/crawler/033_gif_marktplatz_gmg.gif` | `/crawler/033_goslar24-7/033_gif_marktplatz_gmg.gif` |
| `033_goslar24-7` | `/crawler/033_gif_marktplatz_gmg.json` | `/crawler/033_goslar24-7/033_gif_marktplatz_gmg.json` |
| `056_serviceportal` | `/crawler/ui-kit/goslar-ui.css` | `/crawler/056_serviceportal/ui-kit/goslar-ui.css` |
| `056_serviceportal` | `/crawler/ui-kit/goslar-ui.js` | `/crawler/056_serviceportal/ui-kit/goslar-ui.js` |
| `056_serviceportal` | `/crawler/056-serviceportal.json` | `/crawler/056_serviceportal/056-serviceportal.json` |
| `056_serviceportal` | `/crawler/056_serviceportal_index.html` | `/crawler/056_serviceportal/056_serviceportal_index.html` |
| `056_serviceportal` | `/crawler/056_serviceportal_termin.html` | `/crawler/056_serviceportal/056_serviceportal_termin.html` |
| `056_serviceportal` | `/crawler/056_serviceportal_image.png` | `/crawler/056_serviceportal/056_serviceportal_image.png` |
| `060_defi_kataster` | `/crawler/defi-kataster/ui-kit/goslar-ui.css` | `/crawler/060_defi_kataster/ui-kit/goslar-ui.css` |
| `060_defi_kataster` | `/crawler/defi-kataster/ui-kit/goslar-ui.js` | `/crawler/060_defi_kataster/ui-kit/goslar-ui.js` |
| `060_defi_kataster` | `/crawler/defi-kataster/060-defi-kataster.json` | `/crawler/060_defi_kataster/060-defi-kataster.json` |
| `060_defi_kataster` | `/crawler/defi-kataster/index.html` | `/crawler/060_defi_kataster/index.html` |
| `060_defi_kataster` | `/crawler/defi-kataster/script.js` | `/crawler/060_defi_kataster/script.js` |
| `060_defi_kataster` | `/crawler/defi-kataster/style.css` | `/crawler/060_defi_kataster/style.css` |
| `080_bereitschaftsdienste` | `/crawler/ui-kit/goslar-ui.css` | `/crawler/080_bereitschaftsdienste/ui-kit/goslar-ui.css` |
| `080_bereitschaftsdienste` | `/crawler/ui-kit/goslar-ui.js` | `/crawler/080_bereitschaftsdienste/ui-kit/goslar-ui.js` |
| `080_bereitschaftsdienste` | `/crawler/080_bereitschaftsdienste_card.json` | `/crawler/080_bereitschaftsdienste/080_bereitschaftsdienste_card.json` |
| `080_bereitschaftsdienste` | `/crawler/080_bereitschaftsdienste_card.png` | `/crawler/080_bereitschaftsdienste/080_bereitschaftsdienste_card.png` |
| `080_bereitschaftsdienste` | `/crawler/080_bereitschaftsdienste_index.html` | `/crawler/080_bereitschaftsdienste/080_bereitschaftsdienste_index.html` |
| `080_bereitschaftsdienste` | `/crawler/080_bereitschaftsdienste_medizinisch.html` | `/crawler/080_bereitschaftsdienste/080_bereitschaftsdienste_medizinisch.html` |
| `080_bereitschaftsdienste` | `/crawler/080_bereitschaftsdienste_staedtisch.html` | `/crawler/080_bereitschaftsdienste/080_bereitschaftsdienste_staedtisch.html` |
| `080_bereitschaftsdienste` | `/crawler/080_bereitschaftsdienste_sicherheit.html` | `/crawler/080_bereitschaftsdienste/080_bereitschaftsdienste_sicherheit.html` |
| `070_wochenmarkt` | `/crawler/wochenmaerkte/070_wochenmarkt_card.json` | `/crawler/070_wochenmarkt/070_wochenmarkt_card.json` |
| `070_wochenmarkt` | `/crawler/wochenmaerkte/070_wochenmarkt_alle.json` | `/crawler/070_wochenmarkt/070_wochenmarkt_alle.json` |
| `072_karriere` | `/crawler/ui-kit/goslar-ui.css` | `/crawler/072_karriere/ui-kit/goslar-ui.css` |
| `072_karriere` | `/crawler/ui-kit/goslar-ui.js` | `/crawler/072_karriere/ui-kit/goslar-ui.js` |
| `072_karriere` | `/crawler/072_karriere_card.json` | `/crawler/072_karriere/072_karriere_card.json` |
| `072_karriere` | `/crawler/072_jobs.json` | `/crawler/072_karriere/072_jobs.json` |
| `072_karriere` | `/crawler/072_karriere_index.html` | `/crawler/072_karriere/072_karriere_index.html` |
| `072_karriere` | `/crawler/jobs.css` | `/crawler/072_karriere/jobs.css` |
| `072_karriere` | `/crawler/jobs.js` | `/crawler/072_karriere/jobs.js` |
| `073_busflotte` | `/crawler/busflotte/073_busflotte_card.json` | `/crawler/073_busflotte/073_busflotte_card.json` |
| `073_busflotte` | `/crawler/busflotte/073_busflotte_alle.json` | `/crawler/073_busflotte/073_busflotte_alle.json` |

## Temporal

### Worker nach Risiko

| Worker | Crawler | Warum getrennt |
|---|---|---|
| `generic` | alle Config-Crawler (`crawlers/<id>/config.yaml`) | Keine eigene Logik, nur deklarative Selektoren, nur JSON |
| `data` | 001, 014, 027, 040, 045, 073 | Eigener Code, aber nur JSON/XML-Ausgabe |
| `html` | 004, 046, 056, 060, 072, 080 | Schreiben HTML/JS ins Docroot: kompromittiert wäre das Stored XSS auf der Domain |
| `media` | 032, 033, 047 (035 pausiert) | Dekodieren fremde Bilder (Pillow); eigenes Image, nur hier liegt der Decoder |
| `freiwilligen` | 042 | Einziger mit `FREIWILLIGEN_AGENTUR_API_KEY` |
| `wochenmarkt` | 070 | Einziger mit `WOCHENMARKT_CLIENT_ID`/`_SECRET` |
| `health_worker` | – | Liest alle Ausgaben nur lesend, kein Secret |

Jeder Worker läuft mit derselben Härtung wie bisher die Crawler-Container und sieht nur die Ordner seiner
Crawler. Die Gruppen stehen in `crawlers.yaml` (`settings.temporal_workers`, pro Crawler `worker:`),
`scripts/generate-compose.py` erzeugt daraus `compose.yaml`.

### Netze

- `temporal-backend` (`internal: true`): Postgres, Temporal-Server, Schema-Setup. Kein Internet, keine Worker.
- `temporal-frontend`: Temporal-Server, UI, Worker. Die Worker erreichen Temporal und das Internet, aber nicht Postgres.
- Temporal-API (7233) und UI (8080) sind nur an `127.0.0.1` gebunden. Die UI hat keinen Login: nur per SSH-Tunnel
  nutzen (`ssh -L 8080:127.0.0.1:8080 <server>`), nicht über den Webserver veröffentlichen.

### Secrets

- Jeder Worker bekommt nur seine eigenen Secrets einzeln, nicht die ganze `.env`.
- Im Workflow stehen nur die **Namen** der Secrets (`Fetch(secret_params=…, secret_form=…)`); die Werte liest
  die gemeinsame HTTP-Activity aus der Umgebung des Workers und schwärzt sie (`***`) in jeder Fehlermeldung
  (042 schickt seinen Key als Query-Parameter, Fehlermeldungen von requests enthalten die URL). Werte landen so
  nicht in der Temporal-History (Postgres) und nicht in der UI.
- Abgeleitete Geheimnisse wie das OAuth-Token von 070 verlassen die Activity nicht, in der sie entstehen:
  Token holen und damit abrufen ist ein Schritt.
- Alle Abrufe laufen mit Zertifikatsprüfung; die früheren Rückfälle ohne TLS-Prüfung (072, 080) sind entfernt.
- Text aus Quellen, den Dritte pflegen (Händler, Arbeitgeber, Vereine), wird escaped, bevor er in HTML landet
  (`render_template`, 070-Detailtexte); SVG-Logos von Arbeitgebern werden nicht übernommen (072).

### Überwachung

- Jeder Lauf ist in der Temporal-UI sichtbar. Läufe ohne Ausgabe (Skript endet mit Exit 0, schreibt aber nichts;
  Config-Crawler mit 0 Einträgen) sind rot statt still grün.
- Der Schedule `health-check` prüft stündlich, ob jede erwartete Datei jünger ist als zweimal ihr Takt plus
  30 Minuten. Das fängt auch einen ausgefallenen Worker ab, bei dem gar kein Lauf rot wird.
- Eine Benachrichtigung bei roten Läufen gibt es noch nicht; bis dahin die UI bzw. den Daily Health Check der CI ansehen.
