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
