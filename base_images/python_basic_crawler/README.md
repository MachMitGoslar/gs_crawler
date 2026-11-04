# Gemeinsame Dateien der eigenen Crawler-Skripte

Früher das Base-Image aller eigenen Crawler. Seit der Umstellung auf Temporal liegen hier nur noch Dateien,
die das Worker-Image (`temporal/scraper/Dockerfile`) übernimmt:

- `goslar-ui.css`, `goslar-ui.js`: UI-Kit der HTML-Crawler, im Worker unter `/app/ui-kit` (`UI_KIT_DIR`).
  Die Skripte kopieren es in ihren Ausgabeordner (`<id>/ui-kit/`).
- `helpers.py`: kleine Hilfsfunktionen (`ensure_directory_exists`), im Worker auf dem `PYTHONPATH` der Skripte.

Abhängigkeiten der Skripte stehen in `temporal/scraper/requirements.txt` (alle Worker) und
`requirements-media.txt` (nur Worker `media`: Pillow, imageio, numpy).
