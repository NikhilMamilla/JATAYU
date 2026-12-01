# Requests to Nikhil (files Rishith does not own)
Each item: exact change, reason, status. Nikhil applies or declines; Rishith never edits these files himself.

## 1. `docker/docker-compose.yml`: pass the auth and demo variables to the `api` service (needed by Thu 3 Dec)
Reason: the API reads `SAAKSHYA_AUTH_SECRET` and `SAAKSHYA_DEMO_DATA` (both already in `.env.example`), but the `api`
service only sets `SAAKSHYA_ENV: dev`, so `.env` values never reach the container (compose looks for `.env` next to the
compose file, i.e. `docker/`, not the repo root).
Proposed text under `services.api`:
```yaml
    env_file:
      - path: ../.env
        required: false
    environment:
      SAAKSHYA_IN_DEV_CONTAINER: "1"
      SAAKSHYA_ENV: dev
```
(`SAAKSHYA_ENV: dev` in `environment` still wins over `.env`.) Status: OPEN.
Workaround used until then (verified 1 Dec): `docker compose -f docker/docker-compose.yml run --rm --service-ports -e SAAKSHYA_DEMO_DATA=1 api`.

## 2. `.github/CODEOWNERS`: lines for Rishith's files outside `api/routers/`
Reason: CODEOWNERS maps only `/src/saakshya/api/routers/` to Rishith, and that line also covers Hansika's
`uploads.py`/`evidence.py`. Proposed lines (after the existing Rishith block):
```
/src/saakshya/api/app.py            @Rishith1705
/src/saakshya/api/auth.py           @Rishith1705
/src/saakshya/api/deps.py           @Rishith1705
/src/saakshya/api/schemas.py        @Rishith1705
/src/saakshya/api/errors.py         @Rishith1705
/src/saakshya/api/dev_services.py   @Rishith1705
/src/saakshya/api/routers/uploads.py   @hxlatte
/src/saakshya/api/routers/evidence.py  @hxlatte
/tests/api/ /tests/scoring/ /tests/credit_risk/   @Rishith1705
/docs/setup/ /docs/demo/ /docs/weekly/slides/   @Rishith1705
/docs/architecture/api/ /docs/architecture/web/ /docs/architecture/scoring/   @Rishith1705
/spikes/rishith/                    @Rishith1705
```
Status: OPEN.

## 3. `config/app.yaml`: `api:` and `scoring:` sections
Reason and values: CCR-004 item 7 (`bcrypt_cost: 13` from spike R1). Until they exist, the same values are defaults in
`ApiSettings` (`src/saakshya/api/deps.py`), so nothing is blocked. Status: OPEN.

## 4. `Makefile` and `.github/workflows/ci.yml`: run the web checks (review note R-4, 1 Dec)
Reason: `make check` and CI run only the Python checks. The web typecheck and the 47 vitest tests (T-UI-01..14, including the
no-disbursal scan of `web/src`) run only when someone remembers to run them, so a broken UI could merge with CI green.
Proposed `Makefile` target (host section, next to `web-shell`):
```make
web-check:
	$(COMPOSE) run --rm --no-deps --entrypoint sh web -c "npm ci && npm run typecheck && npm test"
```
(add `web-check` to `.PHONY`). Proposed CI step (after the Python checks, same runner, web image built by `make build`):
```yaml
      - name: Web typecheck and tests
        run: make web-check
```
Note for a fresh machine or runner: the `web_node_modules` volume is created root-owned, so the first run may need
`docker compose -f docker/docker-compose.yml run --rm --no-deps --user root --entrypoint chown web 1000:1000 /workspace/web/node_modules`
(`web/README.md`); a Dockerfile-level fix (create `/workspace/web/node_modules` owned by the dev user) would remove that step.
Status: OPEN.
