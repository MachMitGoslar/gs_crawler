#!/bin/bash
# =============================================================================
# Build the base image of the remaining container (068_altstadtfest) locally
# The crawlers run in Temporal workers; their images come from compose.temporal.yaml (build:)
# Usage: ./scripts/build-base-images-local.sh
# =============================================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

echo "🔧 Building GS Crawler Base Images Locally..."
echo "=============================================="
echo ""

cd "$PROJECT_ROOT/base_images"

# Build each base image with local tag (matching what Dockerfiles expect)
build_local() {
    local name=$1
    local dir=$2

    if [ -d "$dir" ]; then
        echo "🏗️  Building $name..."
        docker build -t "ghcr.io/machmitgoslar/gs_crawler_$name:latest" "$dir"
        echo "✅ Built: ghcr.io/machmitgoslar/gs_crawler_$name:latest"
        echo ""
    else
        echo "⚠️  Directory not found: $dir (skipping)"
    fi
}

# Build all base images
build_local "flask_monitor" "flask_monitor"

echo "=============================================="
echo "🎉 Base image built successfully!"
echo ""
echo "Available local images:"
docker images | grep "ghcr.io/machmitgoslar/gs_crawler_" | head -10
echo ""
echo "Next steps:"
echo "  1. Run: docker compose -f compose.dev.yaml -f compose.temporal.yaml up -d --build"
echo "  2. Or:  ./scripts/dev.sh up"
