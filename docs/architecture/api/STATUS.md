# Rishith module status (API, web UI, credit-risk scoring, setup/demo docs)
Last updated: Tue 1 Dec 2026. Status values: DONE / STUB / PLANNED / BLOCKED / CUT. "DONE" only with evidence.

| Item | Status | Evidence / note |
|---|---|---|
| Environment: images build, `make doctor` matches team lock hash | DONE | `spikes/rishith/ENV.md`; hash `1c059808...8975e` |
| Web image: node/npm versions recorded | DONE | node v26.13.1, npm 11.20.0 (`spikes/rishith/ENV.md`) |
| CCR-004 (contracts for API, UI, scoring) | DONE (submitted, awaiting Nikhil's decision) | `docs/contracts/requests/CCR-004-api-scoring.md` |
| v0.1 gap list | PLANNED (Wed 2 Dec, after contracts v0.1) | section 10 of CCR-004 |
| Spike R1: auth behaviours (bcrypt, PyJWT) | DONE (1 Dec) | `docs/architecture/api/spike_verdicts.md`, `spikes/rishith/r1_auth_spike.py`; bcrypt cost 13, catch `jwt.PyJWTError` |
| API design note | PLANNED (Thu 3 Dec) | |
| API skeleton (health, login, me, cases, review, decision, audit) | PLANNED | checkpoint 1 Thu 3 Dec / checkpoint 2 Sat 5 Dec |
| Web design note | PLANNED (Thu 3 Dec) | |
| React shell (login, case list via proxy) | PLANNED | |
| Spike R2: dev loop / Vite proxy | PLANNED | |
| Spike R3: OpenAPI to TypeScript | PLANNED | |
| Scorecard design note | PLANNED (Fri 4 Dec) | |
| Scorecard loader + validation tests | PLANNED (Sat 5 Dec) | |
| Scorecard engine + `scorecard_v1.yaml` (synthetic) | PLANNED (Sun 6 Dec) | |
| Spike R4: scorecard sanity | PLANNED | |
| Credit-Risk design note | PLANNED | |
| Credit-Risk agent stub | PLANNED (after contracts v1.0, Sun 6 Dec) | |
| SETUP guide | PLANNED | Day-1 friction notes in `spikes/rishith/ENV.md` |
| Demo script outline | PLANNED | |
| Week-1 slides | PLANNED | |
| Week-1 report | PLANNED (Sun 6 Dec) | |

## Assumptions recorded (section 19 questions not yet answered)
- Browser for testing: not yet confirmed.
- UI theme: default clean neutral light theme with high contrast, until Rishith says otherwise.
- Ports 5173 and 8000: free on this machine (checked 1 Dec, nothing listening).
