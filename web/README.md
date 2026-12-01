# Saakshya web UI (React + Vite + TypeScript)
Credit officer screens. Decision support only; the PoC uses synthetic data. Design: `docs/architecture/web/web_design.md`.
Node and npm run **only inside Docker** (never on the host). Run every command from the repo root (`~/JATAYU`).

## First time on a machine
```bash
# 1. The node_modules volume is created by Docker as root; give it to your user once:
docker compose -f docker/docker-compose.yml run --rm --no-deps --user root --entrypoint chown web "$(id -u):$(id -g)" /workspace/web/node_modules
# 2. Install exactly what package-lock.json says:
docker compose -f docker/docker-compose.yml run --rm --no-deps --entrypoint npm web ci
```

## Everyday commands
```bash
docker compose -f docker/docker-compose.yml run --rm --no-deps --entrypoint npm web run typecheck
docker compose -f docker/docker-compose.yml run --rm --no-deps --entrypoint npm web run test
docker compose -f docker/docker-compose.yml run --rm --no-deps --entrypoint npm web run gen:api   # after any API change
```
`gen:api` regenerates `src/api/schema.d.ts` from the API's OpenAPI snapshot (`tests/api/snapshots/openapi.json`). Commit the
regenerated file. If the API changed in a way the UI does not handle, `typecheck` fails: that is the point.

## Run the app (API with demo data + UI)
Until compose passes `SAAKSHYA_DEMO_DATA` to the api service (request #1 to Nikhil), use two terminals:
```bash
# terminal 1: API with the three synthetic cases; it prints dev usernames and one-time passwords
docker compose -f docker/docker-compose.yml run --rm --use-aliases --service-ports -e SAAKSHYA_DEMO_DATA=1 api
# terminal 2: the UI dev server
docker compose -f docker/docker-compose.yml --profile app up --no-deps web
```
Open http://127.0.0.1:5173 and sign in with `officer1` and the password printed in terminal 1.
The footer shows "API: reachable" when the proxy path works. Stop with Ctrl+C in both terminals.
If hot reload does not pick up edits (repo under `/mnt/c`, for example), add `-e VITE_USE_POLLING=1` to the web command.

## Production build check
`docker compose -f docker/docker-compose.yml run --rm --no-deps --entrypoint npm web run build` type-checks and writes
`web/dist/` (git-ignored, never committed). Serving the build is not part of Week 1.

## Rules
- Run the Python tests only inside the dev container (Python 3.12); on a host Python 3.13 the OpenAPI snapshot test fails
  because the 422 reason phrase changed.
- Exact versions only; every dependency is recorded in `docs/architecture/web/web_dependencies.md` before it is added.
- Never `npm install <pkg>` to try something; never commit `node_modules` or `dist`; `package-lock.json` IS committed.
- No `dangerouslySetInnerHTML`, no third-party scripts/fonts/CDNs, no `any` without a comment.
