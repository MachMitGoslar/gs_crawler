#!/bin/bash
# =============================================================================
# GS Crawler - Local Development
#
# Startet den ganzen Stack aus compose.yaml: Temporal, UI, Worker pro Gruppe, 068_altstadtfest.
#
#   ./scripts/dev.sh setup         - Ausgabeordner anlegen, .env prüfen
#   ./scripts/dev.sh up            - Stack bauen und starten
#   ./scripts/dev.sh down          - Stack stoppen
#   ./scripts/dev.sh logs [svc]    - Logs verfolgen (optional ein Dienst, z. B. crawler_worker_html)
#   ./scripts/dev.sh ps            - Laufende Dienste
#   ./scripts/dev.sh test [args]   - Crawler lokal ausführen (scripts/test-crawler.py, ohne Docker)
#   ./scripts/dev.sh shell <svc>   - Shell in einem Dienst
#   ./scripts/dev.sh restart [svc] - Dienste neu starten (Worker lesen dabei crawlers.yaml neu)
# =============================================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_ROOT"

# Container laufen mit der eigenen UID/GID, damit die Ausgabedateien dem lokalen User gehören
export CRAWLER_UID="${CRAWLER_UID:-$(id -u)}"
export CRAWLER_GID="${CRAWLER_GID:-$(id -g)}"

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

check_env() {
    if [ ! -f .env ]; then
        echo -e "${YELLOW}⚠️  .env fehlt: cp .env.example .env und Werte eintragen${NC}"
        exit 1
    fi
}

case "${1:-help}" in
    setup)
        check_env
        # Jeder Crawler bekommt nur seinen Ordner httpdocs/crawler/<id>; Docker legt fehlende
        # Bind-Mount-Ordner nicht an (create_host_path: false), also vor dem Start anlegen
        "$SCRIPT_DIR/init-output-dirs.sh"
        echo -e "${GREEN}✅ Setup fertig. Weiter mit: ./scripts/dev.sh up${NC}"
        ;;

    up)
        check_env
        "$SCRIPT_DIR/init-output-dirs.sh" > /dev/null
        docker compose up -d --build
        echo ""
        echo -e "${GREEN}✅ Stack läuft${NC}"
        echo "Temporal UI:   http://localhost:8080"
        echo "Altstadtfest:  http://localhost:5016"
        ;;

    down)
        docker compose down
        ;;

    logs)
        docker compose logs -f ${2:+"$2"}
        ;;

    ps)
        docker compose ps
        ;;

    test)
        shift
        python3 "$SCRIPT_DIR/test-crawler.py" "${@:---all}"
        ;;

    shell)
        if [ -z "${2:-}" ]; then
            echo "Usage: ./scripts/dev.sh shell <service>"
            docker compose ps --services
            exit 1
        fi
        docker compose exec "$2" /bin/sh
        ;;

    restart)
        docker compose restart ${2:+"$2"}
        ;;

    *)
        sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'
        ;;
esac
