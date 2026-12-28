#!/usr/bin/env bash
# The WSL side of demo_live.ps1, the live demo: start | passwords | stop. Synthetic data only.
#   start:     seeds a NEW database file with three cases (spikes/rishith/seed_live_demo.py, which runs the
#              real worker once on them), writes one set of clean synthetic PDFs for the New case step, then starts the
#              API in store mode, the web app and the REAL worker, which keeps running so a newly uploaded case is
#              analysed. Waits until all three are ready. Prints no password.
#   passwords: prints the dev sign-in passwords from the API container's log, to the terminal only.
#   stop:      stops only the three things `start` started. The database and the files stay under data/ (git-ignored).
# The worker command can be replaced with DEMO_WORKER_CMD (one line, run in the dev image from the repo root, with
# SAAKSHYA_DB_PATH and SAAKSHYA_ORIGINALS_DIR set).
set -euo pipefail
cd "$(dirname "$0")/../.."
repo=$PWD
state=data/demo-live.state
compose="docker compose -f docker/docker-compose.yml"
python="docker run --rm -e PYTHONPATH=.:src -v $repo:/workspace -w /workspace -u $(id -u):$(id -g) saakshya-dev:local python"
worker_cmd="${DEMO_WORKER_CMD:-python -m saakshya.orchestrator.main}"

case "${1:-}" in
start)
    if [ -f "$state" ]; then
        echo "STOP: a live demo is already started ($state); run the stop option first"
        exit 1
    fi
    for port in 8000 5173; do
        if curl -s -o /dev/null --max-time 2 "http://127.0.0.1:$port/"; then
            echo "STOP: port $port is in use; stop that program first"
            exit 1
        fi
    done
    mkdir -p data
    stamp=$(date -u +%Y%m%d-%H%M%S)
    db="data/demo-live-$stamp.db"
    originals="data/demo-live-$stamp-originals"
    samples="data/demo-live-$stamp-samples"
    files="data/demo-live-$stamp-files"
    mkdir -p "$originals" "$samples"
    chmod 700 "$originals"
    echo "seeding the three cases (the real worker runs once on them, about a minute)"
    ${python/ saakshya-dev:local/ -e SAAKSHYA_ORIGINALS_DIR=/workspace/$originals -e SAAKSHYA_SAMPLES_DIR=/workspace/$samples saakshya-dev:local} \
        spikes/rishith/seed_live_demo.py "$db" < /dev/null | sed 's/^/  /'
    $python spikes/rishith/demo_live_files.py "$files" < /dev/null > "$files.txt"
    # The state file is written before anything starts, so stop can always find what was started.
    printf 'db=%s\noriginals=%s\nfiles=%s\napi=\nworker=\nweb=0\n' "$db" "$originals" "$files" > "$state"
    # The mail settings, if the owner made the file: only its path is passed on, never what is in it.
    secrets="${SAAKSHYA_SECRETS_FILE:-$HOME/.saakshya/secrets.env}"
    private=()
    [ -f "$secrets" ] && private=(-v "$secrets:/run/saakshya/secrets.env:ro" -e SAAKSHYA_SECRETS_FILE=/run/saakshya/secrets.env)
    # No --rm: Docker starts the API and the worker again after a crash (five times at most), and only a container that
    # is kept can be started again. `stop` removes both.
    api=$($compose --profile app run -d --use-aliases --service-ports -e SAAKSHYA_SERVICES=store \
        -e SAAKSHYA_DB_PATH="$db" -e SAAKSHYA_ORIGINALS_DIR="/workspace/$originals" \
        -e SAAKSHYA_SAMPLES_DIR="/workspace/$samples" -e SAAKSHYA_ASSISTANT_MODEL="${SAAKSHYA_ASSISTANT_MODEL:-}" \
        -e SAAKSHYA_OLLAMA_URL="${SAAKSHYA_OLLAMA_URL:-http://ollama:11434}" "${private[@]}" \
        api < /dev/null 2> /dev/null | tail -1)
    sed -i "s/^api=.*/api=$api/" "$state"
    docker update --restart on-failure:5 "$api" < /dev/null > /dev/null
    # The question box may use the local model: the API joins the closed network of the Ollama container, if it runs.
    if [ -n "${SAAKSHYA_ASSISTANT_MODEL:-}" ]; then
        closed=$(docker network ls --format '{{.Name}}' | grep 'llm_internal$' | head -1 || true)
        [ -z "$closed" ] || docker network connect "$closed" "$api"
    fi
    worker=$(docker run -d --restart on-failure:5 --name "saakshya-demo-worker-$stamp" -e PYTHONPATH=.:src -e SAAKSHYA_DB_PATH="$db" \
        -e SAAKSHYA_ORIGINALS_DIR="/workspace/$originals" -e SAAKSHYA_WORKER_ID="worker-demo-live" \
        -v "$repo:/workspace" -w /workspace -u "$(id -u):$(id -g)" saakshya-dev:local $worker_cmd < /dev/null)
    sed -i "s/^worker=.*/worker=$worker/" "$state"
    $compose --profile app up -d --no-deps web < /dev/null 2> /dev/null
    sed -i "s/^web=.*/web=1/" "$state"
    for _ in $(seq 1 90); do
        if curl -sf -o /dev/null http://127.0.0.1:8000/api/v1/ready && curl -sf -o /dev/null http://127.0.0.1:5173/ \
            && [ "$(docker logs "$worker" 2>&1 | grep -c '^worker started')" -gt 0 ]; then
            echo "READY=http://127.0.0.1:5173"
            echo "FILES=$(wslpath -w "$files")"
            cat "$files.txt"
            exit 0
        fi
        if [ "$(docker inspect -f '{{.State.Running}}' "$worker" 2> /dev/null)" != true ]; then
            echo "STOP: the worker exited; its last lines:"
            docker logs --tail 5 "$worker" 2>&1 | sed 's/^/  /' || true
            exit 1
        fi
        sleep 1
    done
    echo "STOP: the API, the web app or the worker was not ready in 90 s"
    exit 1
    ;;
passwords)
    . "$state"
    # awk reads to the end: if it stopped early, `docker logs` would fail on a long log and so would this script.
    docker logs "$api" 2>&1 | awk '/^DEV ONLY - dev users/ && !seen { on = seen = 1; next } on && /^=+$/ { on = 0 } on'
    ;;
stop)
    [ -f "$state" ] || { echo "nothing to stop"; exit 0; }
    . "$state"
    if [ -n "$worker" ]; then  # SIGTERM: the worker finishes the job in hand, then exits
        docker stop -t 30 "$worker" < /dev/null > /dev/null 2>&1 || true
        docker rm "$worker" < /dev/null > /dev/null 2>&1 || true
    fi
    if [ -n "$api" ]; then
        docker stop -t 5 "$api" < /dev/null > /dev/null 2>&1 || true
        docker rm "$api" < /dev/null > /dev/null 2>&1 || true
    fi
    [ "$web" = 1 ] && $compose --profile app rm -sf web < /dev/null > /dev/null 2>&1 || true
    mv "$state" "$state.last"
    echo "stopped the worker, the API and the web app; the database stays at $db"
    ;;
*)
    echo "usage: demo_live.sh start|passwords|stop"
    exit 2
    ;;
esac
