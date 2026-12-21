# Saakshya task runner. Works on the HOST (forwards into Docker) and INSIDE the dev container.
# No `make` on your host (e.g. plain Windows)? Run:  docker compose -f docker/docker-compose.yml run --rm dev make <target>
COMPOSE := docker compose -f docker/docker-compose.yml
export DEV_UID := $(shell id -u 2>/dev/null || echo 1000)
export DEV_GID := $(shell id -g 2>/dev/null || echo 1000)
M ?=

.DEFAULT_GOAL := help
.PHONY: help build doctor check lint fmt typecheck arch test test-unit chaos test-contract-snapshot test-module lockcheck shell dev gpu up down web-shell web-check

ifeq ($(SAAKSHYA_IN_DEV_CONTAINER),1)
# ---------------- inside the dev container: the real commands ----------------
help:
	@echo "targets: doctor check lint fmt typecheck arch test test-unit test-contract-snapshot test-module M=<name> lockcheck"
doctor:
	python scripts/doctor.py
check: lint typecheck arch test-unit
lint:
	ruff check .
	ruff format --check .
fmt:
	ruff check --fix .
	ruff format .
typecheck:
	mypy src
arch:
	lint-imports
test-unit:
	pytest -m "not slow and not integration and not chaos and not redteam"
chaos:
	pytest -m chaos tests/chaos
test-contract-snapshot:
	pytest -m contract_snapshot
test:
	pytest
test-module:
	@test -n "$(M)" || (echo "usage: make test-module M=<tests subfolder, e.g. ingestion>" && exit 2)
	pytest tests/$(M)
lockcheck:
	uv lock --check
else
# ---------------- on the host: forward to Docker ----------------
help:
	@echo "host targets: build doctor check lint fmt typecheck arch test test-unit test-contract-snapshot test-module M=<name> lockcheck shell up down web-shell web-check"
build:
	$(COMPOSE) build dev web
up:
	$(COMPOSE) --profile app up --build api web
down:
	$(COMPOSE) --profile app down
web-shell:
	$(COMPOSE) run --rm web bash
web-check:
	$(COMPOSE) run --rm --no-deps --user root --entrypoint chown web "$$(id -u):$$(id -g)" /workspace/web/node_modules
	$(COMPOSE) run --rm --no-deps --entrypoint sh web -c "npm ci && npm run typecheck && npm test"
doctor check lint fmt typecheck arch test test-unit chaos test-contract-snapshot lockcheck:
	$(COMPOSE) run --rm dev make $@
test-module:
	$(COMPOSE) run --rm dev make test-module M=$(M)
shell:
	$(COMPOSE) run --rm dev bash
dev gpu:
	@echo "PLANNED for Week 2: full stack (api, worker, web, ollama) is not built yet."; exit 1
endif
