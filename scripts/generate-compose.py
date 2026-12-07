#!/usr/bin/env python3
"""
Generate compose.yaml from crawlers.yaml and infra/compose.template.yaml.

Usage:
    python scripts/generate-compose.py

The template holds the infrastructure (Postgres, Temporal, UI, health worker). This script adds:
- one hardened Temporal worker per group in settings.temporal_workers that has active crawlers;
  each sees only the output folders httpdocs/crawler/<id> and the secrets of its own crawlers
- one container per service outside Temporal (entries without `runtime: temporal`, code in services/<id>/)

The output folders must exist before `docker compose up` (scripts/init-output-dirs.sh),
otherwise Docker would create them as root.
"""

import sys
from collections import defaultdict
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).parent.parent
REGISTRY_FILE = PROJECT_ROOT / "crawlers.yaml"
TEMPLATE = PROJECT_ROOT / "infra" / "compose.template.yaml"
OUTPUT = PROJECT_ROOT / "compose.yaml"
SERVICES_MARKER = "  # @@SERVICES@@\n"
VOLUMES_MARKER = "  # @@VOLUMES@@\n"

CRAWLER_ROOT = "./httpdocs/crawler"
USER = '"${CRAWLER_UID:?CRAWLER_UID fehlt (siehe .env.example)}:${CRAWLER_GID:?CRAWLER_GID fehlt (siehe .env.example)}"'


def load_registry():
    with open(REGISTRY_FILE, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)


def is_enabled(crawler):
    """Crawler können in crawlers.yaml mit `enabled: false` pausiert werden."""
    return crawler.get('enabled', True)


def is_temporal(crawler):
    return crawler.get('runtime') == 'temporal'


def bind_mount(source, target, read_only=False):
    """Bind-Mount in Langform: fehlt der Quellordner, bricht compose ab statt ihn als root anzulegen."""
    lines = [
        "      - type: bind",
        f"        source: {source}",
        f"        target: {target}",
    ]
    if read_only:
        lines.append("        read_only: true")
    lines += [
        "        bind:",
        "          create_host_path: false",
    ]
    return lines


def named_volume(volume):
    """Name eines benannten Volumes (z. B. gs_033_data aus gs_033_data:/data), None bei Bind-Mounts."""
    name = volume.split(':')[0]
    return None if name.startswith(('.', '/')) else name


def check_registry(registry):
    """Every entry needs code that is still built: a crawlers/<id>/ folder (Temporal) or services/<id>/Dockerfile."""
    groups = registry['settings'].get('temporal_workers', {})
    errors = []
    for crawler in registry['crawlers']:
        cid = crawler['id']
        if is_temporal(crawler):
            if crawler.get('worker') not in groups:
                errors.append(f"{cid}: worker '{crawler.get('worker')}' fehlt in settings.temporal_workers")
            folder = PROJECT_ROOT / "crawlers" / cid
            if not any((folder / f).exists() for f in ("config.yaml", "workflow.py", "script.py")):
                errors.append(f"{cid}: crawlers/{cid}/ braucht config.yaml, workflow.py oder script.py")
        elif crawler.get('implementation') == 'config':
            errors.append(f"{cid}: Config-Crawler laufen nur unter Temporal (runtime: temporal, worker: generic)")
        elif not (PROJECT_ROOT / "services" / cid / "Dockerfile").exists():
            errors.append(f"{cid}: weder runtime: temporal noch services/{cid}/Dockerfile")
    if errors:
        sys.exit("❌ crawlers.yaml:\n  " + "\n  ".join(errors))


def worker_lines(group, settings, crawlers, ghcr_prefix):
    """Temporal-Worker, der nur die Crawler seiner Gruppe ausführt."""
    variant = settings.get('image', 'base')
    image = f"{ghcr_prefix}_temporal_worker" + ("" if variant == 'base' else f"_{variant}")
    has_configs = any(c.get('implementation') == 'config' for c in crawlers)
    secrets = sorted({s for c in crawlers for s in c.get('secrets', [])})
    lines = [
        f"  crawler_worker_{group}:",
        "    <<: *hardening",
        f"    image: {image}:latest",
        "    build:",
        "      context: .",
        "      dockerfile: worker/Dockerfile",
        "      args:",
        f"        VARIANT: {variant}",
        f"    user: {USER}",
        "    # Nur Frontend-Netz: Temporal-API und Internet, kein Zugriff auf Postgres",
        "    networks:",
        "      - temporal-frontend",
        # Erst starten, wenn der Namespace angelegt ist (sonst bricht der Abgleich der Schedules ab)
        "    depends_on:",
        "      temporal-create-namespace:",
        "        condition: service_completed_successfully",
        "    environment:",
        "      - TEMPORAL_HOST=temporal",
        "      - TEMPORAL_PORT=7233",
        "      - TEMPORAL_NAMESPACE=${TEMPORAL_NAMESPACE:-default}",
        "      - REGISTRY_FILE=/app/crawlers.yaml",
        f"      - WORKER_GROUP={group}",
    ]
    # Monitoring nur für Gruppen mit überwachten Crawlern; bewusst nicht im Dockerfile, damit ein
    # vertippter Name auffällt statt still einen Default zu nehmen
    if any(c.get('monitor', True) for c in crawlers):
        lines.append("      - GATUS_URL=http://gatus:8080")
    if any(c.get('kuma_token') for c in crawlers):
        lines.append("      - KUMA_LOGGING=true")
        lines.append("      - KUMA_PUSH_BASE=http://monitoring:3001/api/push/")
    # Secrets einzeln durchreichen statt env_file: .env, damit andere Gruppen sie nie sehen
    for secret in secrets:
        lines.append(f"      - {secret}=${{{secret}:?{secret} fehlt (siehe .env.example)}}")
    lines.append("    volumes:")
    lines += bind_mount("./crawlers.yaml", "/app/crawlers.yaml", read_only=True)
    if has_configs:
        # Config-YAMLs vom Host: Selektor-Änderungen wirken ohne neues Image
        lines += bind_mount("./crawlers", "/app/crawlers", read_only=True)
    for crawler in sorted(crawlers, key=lambda c: c['id']):
        cid = crawler['id']
        lines += bind_mount(f"{CRAWLER_ROOT}/{cid}", f"/app/output/{cid}")
        for volume in crawler.get('volumes', []):
            lines.append(f"      - {volume}")
    lines.append("")
    return lines


def service_lines(crawler, ghcr_prefix):
    """Dienst außerhalb von Temporal mit eigenem Container (services/<id>/)."""
    cid = crawler['id']
    lines = [
        f"  {cid}:",
        "    <<: *hardening",
        f"    image: {ghcr_prefix}_{cid}:latest",
        f"    build: ./services/{cid}",
        f"    user: {USER}",
    ]
    if crawler.get('expected_files'):
        lines.append("    volumes:")
        lines += bind_mount(f"{CRAWLER_ROOT}/{cid}", "/app/output")
    if crawler.get('ports'):
        lines.append("    ports:")
        lines += [f'      - "{port}"' for port in crawler['ports']]
    lines.append("")
    return lines


def generate(registry):
    groups = registry['settings'].get('temporal_workers', {})
    ghcr_prefix = registry['settings']['ghcr_prefix']

    by_group = defaultdict(list)
    services = []
    for crawler in registry['crawlers']:
        if not is_enabled(crawler):
            continue
        if is_temporal(crawler):
            by_group[crawler['worker']].append(crawler)
        else:
            services.append(crawler)

    blocks, volumes = [], []
    for group in groups:
        if by_group[group]:
            blocks += worker_lines(group, groups[group], by_group[group], ghcr_prefix)
            for crawler in by_group[group]:
                for volume in crawler.get('volumes', []):
                    name = named_volume(volume)
                    if name and name not in volumes:
                        volumes.append(name)
    if services:
        blocks.append("  # === Dienste außerhalb von Temporal ===")
        for crawler in services:
            blocks += service_lines(crawler, ghcr_prefix)

    template = TEMPLATE.read_text(encoding='utf-8')
    for marker in (SERVICES_MARKER, VOLUMES_MARKER):
        if marker not in template:
            sys.exit(f"❌ Marker {marker.strip()} fehlt in {TEMPLATE}")
    template = ''.join(line for line in template.splitlines(keepends=True) if not line.startswith('# TEMPLATE:'))
    content = template.replace(SERVICES_MARKER, '\n'.join(blocks))
    content = content.replace(VOLUMES_MARKER, ''.join(f"  {name}:\n" for name in volumes))
    header = [
        "# =============================================================================",
        "# GS Crawler Stack: Temporal, Worker pro Gruppe, Dienste",
        "# GENERATED FILE - Do not edit directly!",
        "# Edit crawlers.yaml or infra/compose.template.yaml and run: ./scripts/generate-all.sh",
        "# =============================================================================",
        "",
    ]
    return '\n'.join(header) + content


def main():
    registry = load_registry()
    check_registry(registry)
    print(f"Found {len(registry['crawlers'])} crawlers in registry")
    OUTPUT.write_text(generate(registry), encoding='utf-8')
    print(f"  -> {OUTPUT.name} written")


if __name__ == '__main__':
    main()
