# Rishith: development environment (recorded Tue 1 Dec 2026)

| Item | Value |
|---|---|
| Host OS | Windows 11 Home, build 26300 |
| RAM (host) | 16 GB (15.7 GB usable); WSL2 VM sees about 7.8 GB by default |
| WSL2 | yes: WSL 3.0.5.0, kernel 6.18.58.1-microsoft-standard-WSL2 |
| Linux distro used for the repo | Ubuntu 26.04.1 LTS; clone at `~/JATAYU` (Linux filesystem, not `/mnt/c`) |
| Docker | Docker Desktop, client and engine 29.10.1, WSL2 backend, Ubuntu integration on |
| Docker Compose | v5.8.1 |
| Node (web image) | v26.13.1 (`docker compose -f docker/docker-compose.yml run --rm -T web bash -c "node --version"`) |
| npm (web image) | 11.20.0 |
| Python (dev image) | 3.12.16, uv 0.11.32, tesseract 5.3.0 |
| `uv.lock` sha256 | `1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e` (matches the team value) |
| `make doctor` | ALL PINNED PACKAGES MATCH |
| Browser for UI testing | Google Chrome 158.0.8127.37 (also installed: Microsoft Edge 158.0.4370.45); R2 check run in headless Chrome 158 on 1 Dec |
| GPU | none used for this module |

## Setup notes (friction found on Day 1; feed into docs/setup/SETUP.md)
1. Docker Desktop's own `docker-desktop` distro was the WSL default, so a bare `wsl` command failed; use the Ubuntu terminal
   (or `wsl -d Ubuntu`).
2. Docker Desktop must be running before `make build`; inside Ubuntu the socket appears a few seconds after the engine starts.
3. `make web-shell` is interactive. For a scripted check use
   `docker compose -f docker/docker-compose.yml run --rm -T web bash -c "node --version && npm --version"`.
4. Piping a script into `bash` and calling `docker compose run` without `-T`/`< /dev/null` makes the container swallow the rest of the script.
5. Ruff (0.17.6) also formats ```python blocks inside Markdown files, so `make check` can fail on a docs-only change;
   run `ruff format <file>` in the dev container.
6. Git identity must be set in WSL (`git config --global user.name/user.email`) before the first commit.
