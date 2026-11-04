#!/bin/bash
# =============================================================================
# Startet den Temporal-Stack frisch und prüft den ersten Lauf jedes aktiven Crawlers.
# Genutzt von der CI (Daily Health Check, Tests bei Pull Requests), lokal ebenso nutzbar.
#
# Usage: ./scripts/temporal-smoke-test.sh [--keep]
#   --keep  Stack danach laufen lassen (sonst: down -v)
#
# Erwartet .env mit CRAWLER_UID/GID, POSTGRES_* und den Secrets (siehe .env.example).
# =============================================================================
set -euo pipefail

cd "$(dirname "$0")/.."
COMPOSE=(docker compose -f compose.temporal.yaml)

cleanup() {
    if [ "${1:-}" != "--keep" ]; then
        "${COMPOSE[@]}" down -v --remove-orphans > /dev/null 2>&1 || true
    fi
}
trap 'cleanup "${KEEP:-}"' EXIT
[ "${1:-}" = "--keep" ] && KEEP=--keep

./scripts/init-output-dirs.sh

echo "🚀 Starte Temporal-Stack..."
"${COMPOSE[@]}" up -d --build --wait

echo "⏳ Warte auf den ersten Lauf jedes Crawlers..."
status=0
"${COMPOSE[@]}" exec -T health_worker python -m runtime.smoke || status=$?

if [ "$status" -ne 0 ]; then
    echo ""
    echo "=== Worker-Logs (Fehler) ==="
    "${COMPOSE[@]}" logs --no-color 2>&1 | grep -E "ApplicationError|Traceback|ERROR" | tail -50 || true
fi
exit "$status"
