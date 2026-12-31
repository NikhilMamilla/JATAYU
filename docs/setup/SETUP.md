# Saakshya setup guide (for a student who has never seen the project)
Owner: Rishith. Version: draft v1, Tue 1 Dec 2026. Every command below was run on a fresh clone on that date
(Windows 11 + WSL2 Ubuntu 26.04, Docker Desktop 29.10.1); the friction found is in section 11.
**Supported route for the whole team: Windows + WSL2 + Ubuntu terminal + Docker Desktop (WSL2 backend).**
PowerShell / cmd are **not** supported for project commands. macOS and Linux work the same way from a normal terminal.

## 0. Validation record
| Date | Who / where | Result |
|---|---|---|
| 2026-12-01 | Rishith, fresh clone in a new folder `~/jatayu-fresh` (branch head `2a30987`) on the reference laptop | sections 2, 5, 6, 7 passed: build, doctor (team hash), `make check` 323 passed, web `npm ci` + typecheck + 47 tests, API + UI up, health through the proxy, login, 3 cases, `/docs` 200; lockout and restart recovery checked |
| 2026-12-04 | Saket, fresh clone in a new folder (integration `ab9869a`), warm Docker cache, Ubuntu 26.04 on WSL2, Docker Desktop server 29.9.3 | sections 5, 6, 7, 7b and 8 passed (doctor with the team hash, `make check` 2091 passed, web 49 tests, health, 3 demo cases, `/docs` 200); nine findings fixed in this document |
| pending | a truly new machine (cold Docker cache) and section 4 (token creation) by someone new | not yet done |
**Friction found on 1 Dec and fixed in this document:** (1) the API needs about 10 s before sign-in works (section 7 now says to
wait); (2) two clones on one machine share the compose project name `docker` and therefore containers and the `node_modules`
volume (troubleshooting row added); (3) the exact port-conflict error text (troubleshooting row uses the real message);
(4) earlier on Day 1: Docker Desktop's distro as WSL default, Docker not started, git push password refused, `compose run`
swallowing script input, ruff formatting Markdown code blocks (all in section 11).
**Not validated yet:** a truly new machine with a cold Docker cache (on the reference laptop and on Saket's machine Docker images were
already cached, so `make build` was fast instead of several minutes) and section 4 (token creation) by someone new.

## 1. What you need first
| Need | How to check (in the Ubuntu terminal) | Notes |
|---|---|---|
| WSL2 with Ubuntu | `echo $WSL_DISTRO_NAME; uname -r` prints `Ubuntu` and a kernel ending in `microsoft-standard-WSL2` | open the **Ubuntu** app; `wsl` alone may start Docker's own distro |
| Docker Desktop, WSL2 backend, **Ubuntu integration ON** | `docker info --format '{{.ServerVersion}}'` prints a version | Docker Desktop > Settings > Resources > WSL integration > Ubuntu |
| Git and make | `git --version` and `make --version` | `sudo apt update && sudo apt install -y make git` |
| A GitHub account with access to the repo | you accepted the collaborator invite | pushing needs a token (section 4) |
Nothing else goes on your laptop: Python, Node, npm, Tesseract and every tool run inside Docker.
If `which npm` inside Ubuntu prints a path under `/mnt/c/`, that is the Windows install. Do not use it for this project; web commands run in Docker (section 6).

## 2. Get the code (into the Linux filesystem, not `/mnt/c`)
```bash
cd ~
git clone https://github.com/NikhilMamilla/JATAYU.git
cd JATAYU
git checkout integration && git pull
git checkout -b <type>/<your-name>-<topic>   # type: feat, fix, docs or chore; e.g. docs/saket-answers-4dec
git config core.fileMode false
```
Keep the clone under `~` (for example `~/JATAYU`). Under `/mnt/c/...` everything is much slower and hot reload of the UI may
not notice file changes.

## 3. Branches
| Branch | Who | Rule |
|---|---|---|
| `main` | Nikhil only | protected; never push |
| `integration` | Nikhil merges | every pull request targets this branch |
| `<type>/<your-name>-<topic>` (type: feat, fix, docs, chore) | you | always created from `integration`; one topic; one small pull request per branch, base `integration` |

The five old `feat/<name>-<area>` branches (`feat/nikhil-core`, `feat/hansika-ingestion`, `feat/sathwik-finance-fraud`, `feat/saket-llm-policy-cam`, `feat/rishith-api-ui-risk`) are behind `integration` (5 to 193 commits on 4 Dec 2026) and must not be used as a starting point. They stay on GitHub; nobody deletes them.

## 4. Git identity and pushing (once per machine)
```bash
git config --global user.name "<your GitHub username>"
git config --global user.email "<an email on your GitHub account>"
git config --global credential.helper store      # saves the token in plain text in ~/.git-credentials; or use 'cache --timeout=36000' to keep it in memory only
```
GitHub does **not** accept your account password for `git push`. Create a **classic** personal access token
(github.com > Settings > Developer settings > Personal access tokens > Tokens (classic), scope `repo`, expiry 30-60 days) and paste
it as the password the first time you push. Never put the token in a file in the repo or in a chat.
```bash
git push -u origin <type>/<your-name>-<topic>
```

## 5. Build and check the toolchain
```bash
make build      # builds the Python dev image and the Node web image (first run: several minutes)
make doctor     # versions + uv.lock hash; must end with "ALL PINNED PACKAGES MATCH"
make check      # ruff + mypy + import-linter + unit tests; must be green before every commit
```
`make doctor` must show `uv.lock sha256 : 1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e`.
Note: `make build` re-tags `saakshya-dev:local` and `saakshya-web:local`. These image tags are shared by every clone on the machine; a compose project name (`-p`) separates containers, networks and volumes but not images.
A different hash is a blocker: tell Nikhil, do not "fix" it.

## 6. The web project (first time on a machine)
```bash
# The node_modules volume is created by Docker as root; give it to your user once:
docker compose -f docker/docker-compose.yml run --rm --no-deps --user root --entrypoint chown web "$(id -u):$(id -g)" /workspace/web/node_modules
# Install exactly what web/package-lock.json says, then check:
docker compose -f docker/docker-compose.yml run --rm --no-deps --entrypoint npm web ci
docker compose -f docker/docker-compose.yml run --rm --no-deps --entrypoint npm web run typecheck
docker compose -f docker/docker-compose.yml run --rm --no-deps --entrypoint npm web run test
```

## 7. Run the app (API with the three synthetic demo cases + UI)
Two Ubuntu terminals, both in `~/JATAYU`:
```bash
# Terminal 1: the API with DEV ONLY demo data. It prints four dev users and one-time passwords.
docker compose -f docker/docker-compose.yml run --rm --use-aliases --service-ports -e SAAKSHYA_DEMO_DATA=1 api
# Terminal 2: the UI dev server
docker compose -f docker/docker-compose.yml --profile app up --no-deps web
```
| URL | What |
|---|---|
| http://127.0.0.1:5173 | the UI (sign in as `officer1`, `officer2`, `analyst1` or `admin1` with the password printed in terminal 1) |
| http://127.0.0.1:8000/docs | the API documentation (dev only) |
| http://127.0.0.1:8000/api/v1/health | `{"status":"ok"}` |
**Wait until terminal 1 prints `Application startup complete`** (about 10 seconds: the API hashes the dev passwords with
bcrypt cost 13 at start) before signing in; earlier, the UI says "The server cannot be reached".
Passwords change at every API start; nothing is stored.
**Do not mistype a password 5 times**: 5 failures lock that username from your machine for 15 minutes (`E-AUTH-005`).
Recovery in dev: stop the API (Ctrl+C in terminal 1) and start it again; lockouts reset and new passwords are printed. When you can sign in, the proxy works.
Stop with Ctrl+C in both terminals, then `docker compose -f docker/docker-compose.yml --profile app down`.
If you closed terminal 1 without Ctrl+C, the API container is still running and `down` does not stop it: run `docker ps`, `docker stop <the name containing api-run>`, then `down` again.
Optional: `cp .env.example .env` sets the same variables without `-e` (the `api` service reads `../.env` if it exists; `.env` is git-ignored).

### 7b. Run the API on the real store (SQLite) instead of the demo data
Same two terminals; terminal 1 becomes:
```bash
mkdir -p data/dev-originals   # git-ignored; the database file and the uploaded files live under data/
docker compose -f docker/docker-compose.yml run --rm --use-aliases --service-ports \
  -e SAAKSHYA_SERVICES=store -e SAAKSHYA_DB_PATH=data/dev-store.db \
  -e SAAKSHYA_ORIGINALS_DIR=/workspace/data/dev-originals api
```
- `SAAKSHYA_ORIGINALS_DIR` (an absolute path in the container) switches uploads on. Without it, or in section 7, the upload
  screen shows "Code E-SYS-002". Uploaded files are stored; the worker reads them when an analysis starts. Use synthetic files only.
- The database starts empty: no cases until you create one (UI or `POST /api/v1/cases`). Nothing is fake here, so there
  are no demo cases; a run stays `QUEUED` because nothing here starts the worker (`docker/docker-compose.yml` has no worker service). To analyse cases, use `bash spikes/rishith/demo_live.sh start`, which starts the worker too.
- The case list and case detail show the applicant name you typed when creating the case; the requested amount shows "—" until the worker has read the loan application.
- In dev, the first start creates `officer1`, `officer2`, `analyst1`, `admin1` in the database and prints their passwords **once**.
  They stay the same on later starts. Lost them? Stop the API, delete `data/dev-store.db*`, start again.
- Outside dev (`SAAKSHYA_ENV` not `dev`) no users are created and `SAAKSHYA_AUTH_SECRET` is required.
  `SAAKSHYA_DEMO_DATA=1` together with `SAAKSHYA_SERVICES=store` refuses to start.

### 7c. Send a real e-mail from the box "Tell the customer" (optional)
Without this step the app works as before and the box says "E-mail is not set up on this computer. You can copy the text."
1. Use a Gmail account made for the demo, not your own. Switch on **2-Step Verification** in its Google account (Security).
2. Open https://myaccount.google.com/apppasswords, type a name such as `saakshya-demo`, press **Create**. Google shows an app password of 16 letters **once**. It is not your Gmail password, and you can delete it there at any time.
3. In the Ubuntu terminal:
```bash
mkdir -p ~/.saakshya && chmod 700 ~/.saakshya
cp docs/setup/secrets.env.example ~/.saakshya/secrets.env && chmod 600 ~/.saakshya/secrets.env
nano ~/.saakshya/secrets.env
```
4. Fill in: `SAAKSHYA_MAIL_HOST=smtp.gmail.com`, `SAAKSHYA_MAIL_PORT=465`, `SAAKSHYA_MAIL_USER` and `SAAKSHYA_MAIL_FROM` = the address of that account, `SAAKSHYA_MAIL_PASSWORD` = the 16 letters without spaces, `SAAKSHYA_MAIL_ALLOWED` = who can get a mail:
   - addresses with commas between them: only these. Empty means nobody.
   - `*`, alone or in the list: **any valid address that the officer types**. Such a mail goes to a real person, so check the address before you say yes. When the address is not in the list by name, the mail ends with "This is a student demo with made-up data. It is not a real loan decision." The box shows this line before you confirm.
5. Start the demo again: `demo_live.sh` passes the file to the API container. It never prints it.

Never put this file into the repository or a chat. If other users of the computer can read it, the app says so and does not use it (`chmod 600` repairs it).

### 7d. Give Sarathi wider answers (optional)
Without this step Sarathi answers from the app's own help, the cases and the rules. With it, a **general** question ("how do I calm an angry customer?") goes to an online model. A question in which the app recognises a customer never goes out: a name from the cases, a common Indian name, an amount, a long number, or an unknown word after "my customer". A rare name can still be missed, so don't write a person's name in a general question. Only questions about lending work go online: a question needs at least one word from a fixed list, such as loan, bank or customer. The list can also refuse a valid question; ask it again with one of these words.
1. Make a free account at one of the two providers below and create a key there. Both can be used: the second one is the spare.
2. Put the lines into the same file as in 7c (`~/.saakshya/secrets.env`, `chmod 600`):

| | First, for example Groq | Spare (`_2`), for example NVIDIA |
|---|---|---|
| `SAAKSHYA_GUIDE_URL` | `https://api.groq.com/openai/v1` | `https://integrate.api.nvidia.com/v1` |
| `SAAKSHYA_GUIDE_MODEL` | `openai/gpt-oss-20b` | `meta/llama-3.1-8b-instruct` |
| `SAAKSHYA_GUIDE_KEY` | from console.groq.com/keys | from build.nvidia.com |

3. Start the demo again. Open Sarathi, press the small **?**: it says whether the wider answers are on. The admin can switch them off there.

What we read in the providers' own documents on **26 December 2026** (check them again, they change):
- Groq, model `openai/gpt-oss-20b`: 10 questions a minute, 100 a day, 8,000 tokens a minute, 200,000 a day. The page of your account shows the exact limits. `llama-3.1-8b-instant` and `llama-3.3-70b-versatile` were switched off on 16 August 2026, although older guides still name them.
- Groq writes that it does not keep the questions by default. It may keep some for up to 30 days to look into errors or misuse, and there is a setting to keep nothing. We found no sentence about training.
- NVIDIA: the address and the form of the model names are from its documents. **We did not find** its free limits or what it does with the questions. Read its terms before you use it.
- The app asks at most 10 questions a minute and 80 a day, so that it stays below these limits. The counter starts again when the API starts again.

**Not tried with a real key yet.** The tests use a stand-in model on this computer.

## 8. Commands without `make`
Every make target forwards to Docker; the long form is:
```bash
docker compose -f docker/docker-compose.yml build dev web                 # make build
docker compose -f docker/docker-compose.yml run --rm dev make doctor      # make doctor
docker compose -f docker/docker-compose.yml run --rm dev make check       # make check
docker compose -f docker/docker-compose.yml run --rm dev make test-module M=api   # one module's tests
docker compose -f docker/docker-compose.yml run --rm web bash             # make web-shell
```

## 9. Everyday workflow
1. `git status` and `git branch --show-current` (your own branch).
2. Work only in the folders you own (`.github/CODEOWNERS`, `CONTRIBUTING.md`).
3. `make check` (and the web checks in section 6 if you touched `web/`), then commit with `type(scope): message`.
4. Push your branch; open a pull request with **base: integration** (never `main`). Nikhil reviews and merges.
5. Do not push while your previous pull request is still open (new commits from the same branch join that PR).

## 10. Rules that save time
- Run tests **only inside the dev container** (Python 3.12). On a host Python 3.13 the API's OpenAPI snapshot test fails
  because the 422 reason phrase changed ("Unprocessable Entity" became "Unprocessable Content").
- Never `pip install` or `npm install <package>`; dependencies are requested (Python: `docs/dependency-requests.md`).
- Never commit `.env`, tokens, passwords, `node_modules` or `web/dist`.

## 11. Troubleshooting
| Symptom | Cause | Fix |
|---|---|---|
| `failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine` | Docker Desktop is not running | start Docker Desktop, wait until it says running, retry |
| `The command 'docker' could not be found in this WSL 2 distro` | Ubuntu integration off, or Docker still starting | Settings > Resources > WSL integration > Ubuntu ON; or wait 10-20 s |
| `wsl` opens a shell that has no bash / `execvpe(bash) failed` | Docker Desktop's own distro is the WSL default | open the Ubuntu app, or `wsl -d Ubuntu` |
| `Password authentication is not supported for Git operations` on push | GitHub refuses account passwords | use a classic token (section 4) |
| `make doctor` hash differs from the team value | line endings or an edited `uv.lock` | `git status`; `git checkout -- uv.lock`; keep `core.autocrlf` off inside WSL; tell Nikhil if it persists |
| `Bind for 127.0.0.1:8000 failed: port is already allocated` (or 5173) | another API/UI or old container is running | `docker compose -f docker/docker-compose.yml --profile app down`; `docker ps` and stop the old one |
| `npm ci` fails with `EACCES` in `node_modules` | the volume is root-owned | run the `chown` command in section 6 once |
| UI opens as a blank white page (HTTP 200, no error on screen); the web container log says `EACCES: permission denied, mkdir '/workspace/web/node_modules/.vite/...'` | a directory inside the `node_modules` volume (`.vite`) is root-owned, although the volume itself is yours | give the whole volume to your user once: `docker run --rm -u 0:0 -v docker_web_node_modules:/v saakshya-dev:local chown -R $(id -u):$(id -g) /v` (the volume name is `<compose project>_web_node_modules`; check with `docker volume ls`) |
| `make web-check` or the page tests end with `Test timed out in 5000ms` | the computer is slow or busy | close other programs and run it again; the packages are installed, so the app starts all the same |
| Files created in the container belong to root | `DEV_UID`/`DEV_GID` not set | always use `make` (it sets them) or export `DEV_UID=$(id -u) DEV_GID=$(id -g)` |
| UI does not reload after edits / everything is slow | repo under `/mnt/c` | clone into `~`; or add `-e VITE_USE_POLLING=1` to the web command |
| The UI says "The server cannot be reached" or "The server sent an unexpected answer" | the web container cannot resolve `api` | start the API with `--use-aliases` (section 7) |
| Sign-in says "Too many failed sign-in attempts" (`E-AUTH-005`) | 5 wrong passwords lock that username from that machine for 15 minutes | wait 15 minutes, or (dev) stop and restart the API: lockouts reset and **new** passwords are printed |
| A script stops after the first `docker compose run` | `compose run` reads the rest of the script from stdin | add `-T` and `< /dev/null` to `compose run` in scripts |
| `make check` fails on a Markdown file you edited | ruff also formats ```python blocks inside `.md` | `docker compose -f docker/docker-compose.yml run --rm dev ruff format <file>` |
| Two clones of the repo interfere (shared `node_modules`, stopping each other's containers) | both use the compose project name `docker` (the compose file's folder) | run one clone's stack at a time, or add `-p <name>` to every compose command in the second clone |
| The UI says "The server cannot be reached" right after starting | the API is still starting | wait for `Application startup complete` in terminal 1, reload the page |
| The OpenAPI snapshot test fails with "Unprocessable Content" where the snapshot says "Unprocessable Entity" | tests were run with a host Python 3.13, which renamed the 422 reason phrase | run tests only in the dev container (Python 3.12, section 10): `make check` or `docker compose -f docker/docker-compose.yml run --rm dev pytest ...`; never update the snapshot for this |
| `ModuleNotFoundError` or a different result when running `pytest` on the host | the host has none of the pinned packages, or other versions | same: tests run only in the dev container; never `pip install` on the host to make them pass |
| GPU not visible to Ollama (Saket, Sathwik) | NVIDIA container toolkit missing | use `docker-compose.gpu.yml` (Nikhil's); fallback: run Ollama natively and set `OLLAMA_BASE_URL=http://host.docker.internal:11434` (architecture 15.6) |
