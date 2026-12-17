#!/usr/bin/env bash
# ============================================================
# Gowesan Zero-Downtime Deploy
# ============================================================
# Strategy: Blue-Green with nginx upstream + "down" flag
#
# Architecture:
#   nginx upstream ──┬── :5000 (app)
#                    └── :5001 (app-standby) — normally "down"
#
# Deploy flow:
#   1. Build new image
#   2. Start standby container on port 5001
#   3. Wait for health check
#   4. Swap upstream: mark :5000 down, :5001 active
#   5. Reload nginx (graceful, zero-downtime)
#   6. Stop old app container
# ============================================================

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
UPSTREAM_FILE="/etc/nginx/gowesan-upstream.conf"
UPSTREAM_TMP="/tmp/gowesan-upstream-$$.conf"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

log()  { echo -e "${GREEN}[DEPLOY]${NC} $*"; }
warn() { echo -e "${YELLOW}[WARN]${NC} $*"; }
err()  { echo -e "${RED}[ERROR]${NC} $*"; exit 1; }

# ── Detect which port is currently active ──────────────────
detect_active() {
    if [ ! -f "$UPSTREAM_FILE" ]; then
        err "Upstream file not found: $UPSTREAM_FILE"
    fi

    local line
    line=$(grep -v '^\s*#' "$UPSTREAM_FILE" | grep -v 'down' | grep -oP '127\.0\.0\.1:\K[0-9]+' || true)

    if [ -z "$line" ]; then
        err "Cannot determine active port from $UPSTREAM_FILE"
    fi

    echo "$line"
}

# ── Check preconditions ────────────────────────────────────
check_prereqs() {
    if [ "$EUID" -eq 0 ]; then
        warn "Running as root. nginx reload will work, but docker may need sudo."
    fi

    if ! command -v docker &>/dev/null; then
        err "docker not found"
    fi
    if ! command -v curl &>/dev/null; then
        err "curl not found"
    fi
    if ! command -v nginx &>/dev/null; then
        err "nginx not found"
    fi
}

# ── Main deploy ────────────────────────────────────────────
main() {
    check_prereqs

    local active_port standby_port standby_profile
    active_port=$(detect_active)

    if [ "$active_port" = "5000" ]; then
        standby_port=5001
        standby_profile="deploy"
    else
        standby_port=5000
        standby_profile="default"
    fi

    log "Active port: ${active_port}  →  Deploying to port: ${standby_port}"

    # 1. Build
    log "Building new image..."
    cd "$PROJECT_DIR"
    docker compose build app 2>&1 || err "Build failed"

    # 2. Start standby
    log "Starting standby container on port ${standby_port}..."
    if [ "$standby_profile" = "deploy" ]; then
        docker compose --profile deploy up -d --no-deps app-standby 2>&1
    else
        docker compose up -d --no-deps app 2>&1
    fi

    # 3. Health check loop
    log "Waiting for new instance to become healthy..."
    local max_wait=60
    local waited=0
    local interval=2

    while [ $waited -lt $max_wait ]; do
        if curl -sf "http://127.0.0.1:${standby_port}/health" >/dev/null 2>&1; then
            log "New instance healthy after ${waited}s ✓"
            break
        fi
        sleep "$interval"
        waited=$((waited + interval))
    done

    if [ $waited -ge $max_wait ]; then
        err "New instance failed to become healthy within ${max_wait}s. Aborting."
    fi

    # 4. Swap upstream: mark old port down, new port active
    log "Swapping nginx upstream to port ${standby_port}..."
    sed \
        -e "s/^server 127\.0\.0\.1:${active_port};$/server 127.0.0.1:${active_port} down;/" \
        -e "s/^server 127\.0\.0\.1:${standby_port} down;$/server 127.0.0.1:${standby_port};/" \
        "$UPSTREAM_FILE" > "$UPSTREAM_TMP"

    cp "$UPSTREAM_TMP" "$UPSTREAM_FILE"
    rm -f "$UPSTREAM_TMP"

    # 5. Reload nginx (graceful, zero-downtime)
    log "Reloading nginx..."
    nginx -t 2>&1 || err "nginx config test failed!"
    nginx -s reload 2>&1 || err "nginx reload failed!"
    log "nginx reloaded ✓"

    # 6. Stop old container
    log "Stopping old container (port ${active_port})..."
    if [ "$active_port" = "5000" ]; then
        docker compose stop app 2>&1 || true
        docker compose rm -f app 2>&1 || true
    else
        docker compose --profile deploy stop app-standby 2>&1 || true
        docker compose --profile deploy rm -f app-standby 2>&1 || true
    fi

    log "Deploy complete! Now serving from port ${standby_port} 🚀"
    log "Next deploy will swap back to port ${active_port}"

    # Show running containers
    echo ""
    docker compose ps app app-standby 2>/dev/null || docker ps --filter name=gowesan-app
}

main "$@"
