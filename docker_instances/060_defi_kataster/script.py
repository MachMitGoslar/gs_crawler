import os
import json
import shutil
from datetime import datetime
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent.parent

# OUTPUT_DIR/UI_KIT_DIR setzt der Temporal-Worker; im alten Container bleiben die Pfade unter /app
if os.environ.get("OUTPUT_DIR"):
    OUTPUT_DIR = Path(os.environ["OUTPUT_DIR"])
elif Path("/app/output").exists():
    OUTPUT_DIR = Path("/app/output")
else:
    OUTPUT_DIR = REPO_ROOT / "httpdocs" / "crawler" / "060_defi_kataster"

# Der Registry-Eintrag erwartet aktuell den historischen Dateinamen mit
CARD_OUTPUT_FILES = (
    "060-defi-kataster.json",
)

STATIC_ASSETS = ("index.html", "script.js", "style.css")
UI_KIT_FILES = ("goslar-ui.css", "goslar-ui.js")
UI_KIT_OUTPUT_DIR = "ui-kit"
LOCATIONS_FILE = "data.json"
SOURCE_LOCATIONS_FILE = SCRIPT_DIR / LOCATIONS_FILE


MAP_URL = "https://crawler.goslar.app/crawler/060_defi_kataster/index.html"
IMAGE_URL = None

PUBLISHED_AT = datetime.now().strftime("%Y-%m-%dT%H:%M")


CARD = {
    "title": "Defibrillatoren-Kataster Goslar",
    "description": (
        "Schnell den nächsten Defibrillator in Goslar finden: "
        "Standorte, Verfügbarkeit und Navigation in der Kartenansicht."
    ),
    "image_url": IMAGE_URL,
    "call_to_action_url": MAP_URL,
    "published_at": PUBLISHED_AT,
}


def ensure_output_dir():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def write_json(data):
    for filename in CARD_OUTPUT_FILES:
        path = OUTPUT_DIR / filename
        with path.open("w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        print(f"Gespeichert: {path}")


def write_locations():
    for map_dir in map_output_dirs():
        map_dir.mkdir(parents=True, exist_ok=True)
        path = map_dir / LOCATIONS_FILE
        shutil.copyfile(SOURCE_LOCATIONS_FILE, path)
        print(f"Gespeichert: {path}")


def publish_static_assets():
    for map_dir in map_output_dirs():
        map_dir.mkdir(parents=True, exist_ok=True)

        for asset in STATIC_ASSETS:
            source = SCRIPT_DIR / asset
            if not source.exists():
                continue
            target = map_dir / asset
            shutil.copyfile(source, target)
            print(f"Kopiert: {target}")


def publish_ui_kit():
    source_dir = resolve_ui_kit_dir()

    for map_dir in map_output_dirs():
        target_dir = map_dir / UI_KIT_OUTPUT_DIR
        target_dir.mkdir(parents=True, exist_ok=True)

        for filename in UI_KIT_FILES:
            source = source_dir / filename
            target = target_dir / filename
            shutil.copyfile(source, target)
            print(f"Kopiert: {target}")


def resolve_ui_kit_dir():
    image_ui_kit_dir = Path(os.environ.get("UI_KIT_DIR", "/app/ui-kit"))
    if image_ui_kit_dir.exists():
        return image_ui_kit_dir
    return REPO_ROOT / "base_images" / "python_basic_crawler"


def map_output_dirs():
    return (OUTPUT_DIR,)


def main():
    ensure_output_dir()
    write_json(CARD)
    write_locations()
    publish_static_assets()
    publish_ui_kit()


if __name__ == "__main__":
    main()
