#!/usr/bin/env bash
# Prints the officer1 one-time password of the running DEV ONLY API container (SETUP section 7). Used only by
# browser_run_w2_rs_03.ps1; the password never goes into a file, a screenshot or the run log.
set -euo pipefail
name=$(docker ps --format '{{.Names}}' < /dev/null | grep api-run | head -1)
docker logs "$name" 2>&1 | awk '$1=="officer1"{print $2}' | tail -1
