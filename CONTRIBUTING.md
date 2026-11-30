# Contributing (Team Abhyudaya)

## Golden rules
1. Work only inside the folders you own (see `.github/CODEOWNERS`). Need something elsewhere? Ask Nikhil.
2. `src/saakshya/contracts/` is owned by Nikhil alone. Need a change? Copy `docs/templates/ccr.md` to `docs/contracts/requests/CCR-NNN.md` and message Nikhil.
3. Never push to `main`. Never force-push. Work on your own branch, open a PR into `integration`.
4. Run `make check` before every commit. If it is red, do not commit.
5. All Python runs in Docker. Do not install Python packages on your laptop.
6. Do not edit `pyproject.toml` or `uv.lock`. Add a row to `docs/dependency-requests.md`.
7. Money is integer paise. No `float` in contracts or kernel. Numbers come from deterministic code, never from an LLM.
8. Never commit real customer data, secrets, models or `.env`.

## Branches
`feat/nikhil-core`, `feat/hansika-ingestion`, `feat/sathwik-finance-fraud`, `feat/saket-llm-policy-cam`, `feat/rishith-api-ui-risk`.
Merges go branch -> `integration` (PR, CI green) -> `main` (Nikhil only).

## Commits
Small and frequent. Format: `type(scope): message` such as `feat(ingestion): add filename sanitiser`.
Types: feat, fix, test, docs, refactor, chore.
