# Saakshya

Evidence-driven multi-agent MSME loan underwriting desk. Virtusa Jatayu Season 6, Use Case 1. Team Abhyudaya, BVRIT Narsapur.

**Decision support only.** The system never disburses money. A human credit officer approves or rejects every case.
Final deadline: 31 Dec 2026.

## Start here (everyone, once)
1. Install Docker Desktop (Windows: use WSL2 backend; clone inside the WSL filesystem, not `/mnt/c`).
2. Clone and enter the repo:
   ```
   git clone https://github.com/NikhilMamilla/JATAYU.git
   cd JATAYU
   git checkout integration && git checkout -b <type>/<your-name>-<topic>   # naming rule in CONTRIBUTING.md
   ```
3. Build the shared toolchain and verify it:
   ```
   make build
   make doctor
   make check
   ```
   No `make` on your machine (plain Windows)? Use the long form for any target:
   ```
   docker compose -f docker/docker-compose.yml build dev
   docker compose -f docker/docker-compose.yml run --rm dev make doctor
   docker compose -f docker/docker-compose.yml run --rm dev make check
   ```
4. Paste the output of `make doctor` to Nikhil. The `uv.lock sha256` line must match everyone's.

## Targets
| Command | What it does |
|---|---|
| `make build` | build the dev image |
| `make doctor` | print the toolchain fingerprint and verify pins |
| `make check` | ruff, mypy, import-linter, unit tests (must be green before every commit) |
| `make test` | all tests |
| `make test-module M=ingestion` | tests in `tests/ingestion` only |
| `make fmt` | auto-format |
| `make shell` | shell inside the container |

## Layout
Read `docs/architecture/saakshya_architecture.md` first. Code lives in `src/saakshya/` in layers
(contracts -> store/kernel/llm -> ingestion -> agents -> orchestrator -> api); `make arch` enforces the import rules.
Ownership by folder is in `.github/CODEOWNERS`. Working rules are in `CONTRIBUTING.md`.
