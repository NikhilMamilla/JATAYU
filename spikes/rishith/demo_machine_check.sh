#!/usr/bin/env bash
# The WSL side of demo_machine_check.ps1: start | report | stop. Synthetic data only. It prints no password.
#   start:  refuses unless the checkout is clean and has the same files as the `integration` tip (its tree equals the
#           tip's tree, so an extra empty commit is accepted; ANY_COMMIT=1 skips that, for testing the script), seeds a NEW database file, then starts the API in store mode and the UI.
#   report: what the uploads left in the store, and what the real worker makes of them.
#   stop:   stops only the two containers that `start` started. The database file stays under data/ (git-ignored).
set -euo pipefail
cd "$(dirname "$0")/../.."
state=data/demo-check.state
compose="docker compose -f docker/docker-compose.yml"
python="docker run --rm -e UPLOAD_RUN_PDF_PASSWORD -e PYTHONPATH=.:src -v $PWD:/workspace -w /workspace -u $(id -u):$(id -g) saakshya-dev:local python"

case "${1:-}" in
start)
    git fetch -q origin +refs/heads/integration:refs/remotes/origin/integration < /dev/null
    head=$(git rev-parse HEAD)
    tip=$(git rev-parse origin/integration)
    if [ "${ANY_COMMIT:-0}" != 1 ]; then
        [ "$(git rev-parse "$head^{tree}")" = "$(git rev-parse "$tip^{tree}")" ] \
            || { echo "STOP: this checkout is $head, integration is $tip, and their files differ"; exit 1; }
        [ -z "$(git status --porcelain --untracked-files=no)" ] || { echo "STOP: tracked files are changed"; exit 1; }
    fi
    for port in 8000 5173; do
        if curl -s -o /dev/null --max-time 2 "http://127.0.0.1:$port/"; then
            echo "STOP: port $port is in use; stop that program first"
            exit 1
        fi
    done
    stamp=$(date -u +%Y%m%d-%H%M%S)
    db="data/demo-check-$stamp.db"
    files="data/demo-check-$stamp-files"
    originals="data/demo-check-$stamp-originals"
    mkdir -p "$originals"
    chmod 700 "$originals"
    $python spikes/rishith/seed_real_worker_cases.py seed "$db" < /dev/null
    case_id=$($python spikes/rishith/upload_run_helper.py prepare "$db" "$files" < /dev/null | tail -1)
    api=$($compose --profile app run -d --rm --use-aliases --service-ports -e SAAKSHYA_SERVICES=store \
        -e SAAKSHYA_DB_PATH="$db" -e SAAKSHYA_ORIGINALS_DIR="/workspace/$originals" api < /dev/null 2> /dev/null | tail -1)
    printf 'db=%s\noriginals=%s\napi=%s\n' "$db" "$originals" "$api" > "$state"
    $compose --profile app up -d --no-deps web < /dev/null 2> /dev/null
    for _ in $(seq 1 60); do
        if curl -sf -o /dev/null http://127.0.0.1:8000/api/v1/ready && curl -sf -o /dev/null http://127.0.0.1:5173/; then
            echo "COMMIT=$head"
            echo "TIP=$tip"
            echo "CASE=$case_id"
            echo "FILES=$(wslpath -w "$files")"
            exit 0
        fi
        sleep 1
    done
    echo "STOP: the API or the UI did not start in 60 s"
    exit 1
    ;;
report)
    . "$state"
    $python spikes/rishith/upload_run_helper.py report "$db" "/workspace/$originals" < /dev/null
    ;;
stop)
    [ -f "$state" ] || exit 0
    . "$state"
    docker stop -t 5 "$api" < /dev/null > /dev/null 2>&1 || true
    $compose --profile app rm -sf web < /dev/null > /dev/null 2>&1 || true
    mv "$state" "$state.last"
    echo "stopped"
    ;;
*)
    echo "usage: demo_machine_check.sh start|report|stop"
    exit 2
    ;;
esac
