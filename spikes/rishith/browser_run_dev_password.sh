#!/usr/bin/env bash
# Prints the one-time password of a dev user (default officer1) of the running DEV ONLY API container (SETUP
# section 7). Used only by the browser-run scripts in this folder; the password never goes into a file, a screenshot
# or the run log.
set -euo pipefail
user="${1:-officer1}"
name=$(docker ps --format '{{.Names}}' < /dev/null | grep api-run | head -1)
docker logs "$name" 2>&1 | awk -v u="$user" '$1==u{print $2}' | tail -1
