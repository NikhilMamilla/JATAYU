# Rishith module status (API, web UI, credit-risk scoring, setup/demo docs)
Last updated: Fri 4 Dec 2026. Status values: DONE / STUB / PLANNED / BLOCKED / CUT. "DONE" only with evidence.

| Item | Status | Evidence / note |
|---|---|---|
| Environment: images build, `make doctor` matches team lock hash | DONE | `spikes/rishith/ENV.md`; hash `1c059808...8975e` |
| Web image: node/npm versions recorded | DONE | node v26.13.1, npm 11.20.0 (`spikes/rishith/ENV.md`) |
| CCR-004 (contracts for API, UI, scoring) | DONE: decided by Nikhil; all in contracts 1.0.0 | `docs/contracts/requests/CCR-004-api-scoring.md`; decisions in `docs/contracts/decisions/CCR-003-004-decisions.md` section B: items 1, 2, 3, 5, 7, 9, 11 ACCEPTED, 4 and 6 ACCEPTED with changes, 8 ANSWERED; addendum A1-A9 ACCEPTED (`CCR-003-004-supplement.md`); request 5a and #8 landed in 0.2.5 (CCR-005) |
| v0.1 gap list | DONE (2 Dec) | CCR-004 section 10, against contracts v0.1 (`2bcf6c5`); top gap: KYC/Udyam/Bureau parsed types have no fields |
| Spike R1: auth behaviours (bcrypt, PyJWT) | DONE (1 Dec) | `docs/architecture/api/spike_verdicts.md`, `spikes/rishith/r1_auth_spike.py`; bcrypt cost 13, catch `jwt.PyJWTError` |
| API design note | DONE (1 Dec) | `docs/architecture/api/api_design.md`: catalogue, auth, envelope, idempotency, security, 44-row failure table, test plan, open questions |
| API skeleton: app factory, error envelope, request-id / body-limit / security-header middleware, optional Hansika routers | DONE (1 Dec) | `src/saakshya/api/{app,deps,errors,schemas}.py`; T-API-01..27 |
| `/api/v1/health`, `/api/v1/ready`, OpenAPI + `/docs` in dev only | DONE (1 Dec) | live container checked |
| OpenAPI snapshot + no-disbursal wording test | DONE (1 Dec) | `tests/api/snapshots/openapi.json`, T-API-26/27 |
| Login, me, logout (bcrypt cost 13, HS256, lockout, jti revocation, role re-read per request) | DONE (1 Dec) | `api/auth.py`, `api/routers/auth.py`; T-AUTH-01..24; live container: login + /auth/me OK |
| Dev services: 3 synthetic cases (A clean, B circular trading, C hidden instruction), random dev passwords | STUB (DEV ONLY, by design), kept | `api/dev_services.py`; only with `SAAKSHYA_ENV=dev` + `SAAKSHYA_DEMO_DATA=1`, refuses to start otherwise; follows contract statuses since 3 Dec (QUEUED, AWAITING_APPROVAL, CLEARED); mimics E-DEC-001/002/006/007 for demo only |
| API on contract enums; write audits in the services layer | DONE (3 Dec, `e74affe`) | API uses `contracts` CaseStatus/ObjectionStatus/Role/...; create/start/answer audit inside the services (no double audit with the store); create takes the applicant label only; snapshot + `schema.d.ts` regenerated; UI labels for all 11 statuses |
| `LifecycleServices`: the real `Services` over `store.lifecycle` | DONE (3 Dec, `ac13cf2`) | `api/lifecycle_services.py`; `SAAKSHYA_SERVICES=store` + `SAAKSHYA_DB_PATH`; any env, no demo data needed; decisions go through `finalize_decision` |
| Real-store tests | DONE (3 Dec) | `tests/api/test_lifecycle_services.py` T-API-90..107 (22 tests) on a real SQLite file: login; one job per run, second start 409; E-DEC-001, E-DEC-002, E-DEC-004 (store's own), E-DEC-005, E-DEC-007; analyst 403 at API and store; idempotent replay from the store; ledger row only via `finalize_decision`; audit chain verifies; nothing named disburse. ASSUMPTION: a TEST ONLY helper stands in for the worker (proposal, CAM, objections, AWAITING_APPROVAL) |
| Live check on the real store | DONE (3 Dec) | api container with `SAAKSHYA_SERVICES=store`: `/ready` ok, dev users created once, officer login, analyst creates a case (DRAFT, synthetic), case list shows it |
| Cases list/detail, review packet | DONE on both services (3 Dec) | real store: applicant label from `CaseRecord.applicant_name` since 4 Dec (5a); status history = creation + current only, filter/count by paging (request #5b/e) |
| Contracts 0.2.5 sync | DONE (4 Dec), `integration` at `41a2b5a` | applicant name (5a) shown as plain text (T-API-92, T-API-113, T-UI-12); `start_run` store guard (5d, PR #39) mapped to E-API-008 (T-API-110..112); username taken -> E-API-009 (T-API-109); error wording reviewed for E-UPL / E-ING / E-LLM / E-POL (codes, statuses, retryable unchanged; E-UPL-010 text corrected: a `doc_short` clash, not identical content); web types rebuilt, UI messages for E-API-009, E-SYS-003, E-LLM-001..007, E-POL-001..008; OpenAPI snapshot unchanged |
| Create case, start run | DONE on the store (3 Dec) | start_run enqueues one job, status QUEUED; no worker yet, so a case stays QUEUED outside tests |
| Upload screen on the real upload API (W3-RS-03, 21 Dec) | WORKING up to "stored", IN_REVIEW; slot fields PLANNED | T-UI-60 to T-UI-63; browser run in store mode on synthetic files, `docs/demo/w3-upload-api/`. **Known limit:** the worker refuses every uploaded document (bank statement E-ING-010, other types E-ING-004). The bank statement slot fields wait for an API field (`REQUESTS_TO_NIKHIL.md` #9) |
| Run again after INTERRUPTED (web button, 21 Dec) | STUB for the demo (Nikhil, 21 Dec); IN_REVIEW | The button sends the real `POST /cases/{id}/runs` and run 2 is queued (browser run, 21 Dec). **Known limit:** on seeded documents run 2 stops at "Needs documents", because seeded records exist only for run 1. Retry with uploaded documents: UNCHECKED |
| Answer objection, decision (binding values, blocking, idempotency) | DONE on the store (3 Dec) | `finalize_decision` decides; router maps refusals (T-API-80/81) |
| Audit list, audit verify | DONE on the store (3 Dec) | store hash chain; action filter and count done in the adapter (request #5f) |
| API tests (3 Dec) | DONE | `make check` 1175 passed (incl. `tests/api` T-API-90..107); web: vitest 48 passed / 8 files, `tsc` clean |
| Requests to Nikhil #5 (store reads/guards) and #6 (`.env.example`) | #5a, #5c, #5d DONE; #5b, #5e, #5f, #5g and #6 OPEN (4 Dec) | `REQUESTS_TO_NIKHIL.md`; nothing blocked, each removes an adapter workaround; #8 DONE (E-API-009) |
| General rate limiting (E-API-004), refresh tokens, CSP for static UI | PLANNED | api_design.md section 6 |
| Requests to Nikhil #1-#4 (compose env, CODEOWNERS, app.yaml, web checks) | #1, #4 DONE; #2 applied (one new line asked); #3 OPEN | `docs/architecture/api/REQUESTS_TO_NIKHIL.md` |
| Web design note (incl. decision-screen rules, token decision, a11y) | DONE (1 Dec) | `docs/architecture/web/web_design.md` |
| Web dependencies recorded (versions, licences, dates, >= 14 days old) | DONE (1 Dec) | `docs/architecture/web/web_dependencies.md`; `npm audit`: 0 vulnerabilities |
| React shell: login, protected routes, case list, case detail + review summary, synthetic banner, API health footer | DONE (1 Dec) | `web/src/`; `package-lock.json` committed; via the proxy: login + 3 cases (curl, R2) |
| Web typecheck + tests | DONE (1 Dec); updated 4 Dec | `tsc --strict` clean; vitest 59 passed / 9 files (T-UI-01..15), Fri 4 Dec on `integration` `36a09a3` and on `feat/rishith-freeze-adapters-and-report` |
| OCR confidence wording (CCR-001 Addendum D.2) | DONE as a function + test (4 Dec); no screen shows it yet | `web/src/lib/ocrConfidence.ts`, T-UI-15: "Lowest page confidence: N%", "Pages flagged for review: N" and one neutral note; no comparison with a threshold; decision in `docs/architecture/web/web_design.md` section 10. The upload and evidence screens that will use it are PLANNED (Week 2) |
| Store mode: applicant and amount on the case list | Checked on a real run (4 Dec) | API in store mode on a fresh database + web dev server; analyst1 created a case, officer1 read list and detail through the UI proxy: `applicant_label` as typed, `requested_amount_paise` null before and after the run was queued (no parsed loan application), shown as "—". One line in `docs/setup/SETUP.md` 7b. Not looked at in a browser window by me (WSL has no route to a Windows browser's debug port); rendering covered by T-UI-12 and `formatInrOrDash` |
| Web API types (contracts 0.2.6) | DONE (4 Dec) | `npm run gen:api` from the unchanged snapshot: `AuditAction` gains `RECORD_REPLACED`; nothing else changed |
| Contracts 1.0.0 freeze (tag `contracts-v1.0`, PR #66) | DONE (4 Dec), batch C | whole suite green on 1.0.0 with no change to my paths (`make check` 2162 passed, 4 xfailed on the fresh branch); OpenAPI snapshot rebuilt with `SAAKSHYA_UPDATE_SNAPSHOTS=1` and `schema.d.ts` with `npm run gen:api` on purpose: both byte-identical (the freeze changed only `CONTRACT_VERSION`, which the API schema does not carry; `info.version` is the API's own 0.1.0) |
| Decision screen (Approve for sanction / Reject / Send back) | PLANNED (Week 2/3) | rules written; `useIdempotencyKey` + `SubmitOnceButton` built and tested |
| Evidence viewer (W3-RS-02) | DONE (#211) | reads `GET /api/v1/cases/{case_id}/evidence/{ev_id}` in `routers/cases.py` (ruled 15 Dec; no separate evidence router). On the DEV ONLY demo cases the text is a labelled placeholder; in store mode it is the stored row |
| Spike R2: dev loop / Vite proxy | DONE (1 Dec) | `spike_verdicts.md`; no polling needed; browser check done (Chrome 158) |
| Spike R3: OpenAPI to TypeScript | DONE (1 Dec) | `spike_verdicts.md`; schema change breaks typecheck as intended |
| Scorecard design note (factors, cut-offs, knock-outs, thin-file, missing data, hash, validation, 29-row edge table) | DONE (1 Dec) | `docs/architecture/scoring/scorecard_design.md` |
| Strict YAML loader (duplicate keys, floats, dates, tags refused) | DONE (1 Dec) | `kernel/scoring/safe_yaml.py`; T-SCR-01..06 |
| Scorecard loader + validation | DONE (1 Dec) | `kernel/scoring/{schema,loader,hashing}.py`; T-SCR-10..19 |
| Scorecard engine | DONE (1 Dec) | `kernel/scoring/engine.py`; T-SCR-40..55; property tests T-SCR-70..74 (hypothesis) |
| `scorecard_v1.yaml` (synthetic, standard + thin-file) | DONE (1 Dec); 1.1.0 on 7 Dec (W2-RS-08: min weight 80) | `config/scoring/`; validated by the loader; hash `f5d69ba95f5046a9...` (1.0.0 was `83aef9d3e0fd36a7...`) |
| Scoring tests | DONE (1 Dec) | `tests/scoring/`: 130 passed, 0 failed, 0 skipped; coverage `kernel.scoring` 96% (branch); mypy strict clean; no-float test green; `make check` 248 passed. Fri 4 Dec: 147 passed, `kernel.scoring` 92 % (branch) |
| `ScoreResult` -> contracts `RiskAssessment` adapter | DONE (2 Dec, contracts 0.2.2); checked against 1.0.0 (4 Dec) | `kernel/scoring/adapter.py`; T-SCR-90..98 (grades A-E, INCONCLUSIVE, caps + finding ids, JSON round trip, hash pinned / mismatch refused, contract validators); only `risk.py` change since 0.2.2 is `scored_weight_pct` strict int (0.2.3), already an int; T-SCR-99: no float in the scorecard core source, every number in the adapter's JSON an int |
| Spike R4: scorecard sanity | DONE (1 Dec) | `spike_verdicts.md`; 12 profiles, spread A1 B2 C3 D2 E4; P12 surprise sent for review |
| Credit-Risk design note (flow, PAN/GSTIN/Udyam rules with sources, name matching, outputs, failure ladder) | DONE (1 Dec) | `docs/architecture/scoring/credit_risk_design.md` |
| Scorecard fact-building table (16 facts + identity inputs -> contract fields) | DONE (2 Dec); updated 3 Dec for contracts 0.2.3 and A6-A9 | `credit_risk_design.md` section 8: rows 2-4, 7-15, 17, 20, 22, 24 now say what is decided (supplement item 34) |
| Fact table in code (`build_fact_table`) | DONE (3 Dec, contracts 0.2.3); not called by the agent yet (agent STUB) | `agents/credit_risk/facts.py` + `kernel/scoring/vintage.py`; T-CRF-01..14: one candidate or MISSING (A6/A9, never first-wins), FRAUD counts = OPEN Fraud findings only (A7), vintage in whole months from `ctx.clock` (A8), UNKNOWN bureau/KYC never the applicant's, shuffle-determinism test |
| CCR-004 addendum A (A1-A9) | A1-A5 in contracts 0.2.3; A6-A9 ACCEPTED (supplement, 3 Dec) | CCR-004 section 12.1; `docs/contracts/decisions/CCR-003-004-supplement.md` |
| Contracts 0.2.3 sync (Step 5) | DONE (3 Dec), fast-forward to `be89d13` | DPD rename: no use left in `src` (spike already renamed on `integration`); no local upload types to replace (`UploadSession`/`UploadChunkAck` are Hansika's router, Week 2); strict ints: the API builds views from contract ints, nothing to change; `create_user` (5c) wired; web types regenerated, UI messages for E-UPL-001..010 / E-ING-001..011 added (PROVISIONAL wording until Hansika's table, Fri 4 Dec 12:00) |
| PAN / GSTIN / Udyam structure validators + name normaliser/matcher | DONE (1 Dec) | `agents/credit_risk/identity.py`; `tests/credit_risk/` 75 passed (T-KYC) |
| Credit-Risk agent stub | STUB, DONE (2 Dec, contracts 0.2.2); checked against 1.0.0 (4 Dec) | `agents/credit_risk/agent.py` (`IS_STUB = True`); T-CR-01..06: AgentOutput schema round trip, nothing fabricated, no port touched (incl. `ctx.llm`); T-CR-07 (4 Dec): the package imports nothing from `llm`, `store`, `ingestion`, `orchestrator` or `api` (fails when such an import is planted); lint-imports 5 kept; `tests/credit_risk` 109 passed, `agents.credit_risk` 98 % (branch) |
| Real Credit-Risk agent | PLANNED (Week 2) | |
| SETUP guide v1 | DONE (1 Dec), validated on a fresh clone by Rishith | `docs/setup/SETUP.md` section 0; teammate fresh-clone run done by Saket, fixes applied by Nikhil (PR #62, 4 Dec) |
| Demo script (incl. R-1 lockout recovery) | DONE, final for Week 1 (4 Dec) | `docs/demo/DEMO_SCRIPT.md`: every API step run on 4 Dec through the UI proxy with demo data (wrong password E-AUTH-001; 3 cases; A approved; B refused E-DEC-002 then rejected; C text verbatim, answer CLEARED, old screen E-DEC-001, no reason E-DEC-007, approved with reason; audit chain ok; old token 401 after sign-out; restart resets the demo data); screen labels corrected to the UI's own ("Awaiting approval"); screens last viewed in a browser 3 Dec |
| `npm run build` (R-2) | DONE (1 Dec) | `web/package.json`; build ok, `web/dist` git-ignored |
| Week-1 slides (PDF) | v5, owner-checked (4 Dec), built against Nikhil's outline | `docs/weekly/slides/week1_slides.md` + `week1.pdf` (8 slides, 38963 bytes, page text checked: no personal data or secrets); same slides and owners as `outline_week1.md`; counts re-measured on `integration` `36a09a3` (make check 2162, web 59, ingestion 159, rest unchanged), shown with PR #69's two tests (scoring 147, identity/fact 109, make check 2164); contracts 1.0.0 frozen; Intake STUB (PR #65); owner check: slides 1-5 and 8 no change, slide 6 corrected by Saket |
| R4 extension (6 edge profiles) | DONE (1 Dec) | `spike_verdicts.md` |
| R4 rerun on Nikhil's synthetic scenarios A, B, B-single, C (seed 1) | DONE (3 Dec) | `spikes/rishith/r4_synthetic_rerun.py`, `spike_verdicts.md`; strict pass: all INCONCLUSIVE (no fraud detector: Fraud agent STUB); with ASSUMPTION stand-ins A = A, C = A (identical facts to A, instruction reaches no fact), B and B-single INCONCLUSIVE (bank-only bundles, 60 % data); bands not tuned; request #7. Rerun 4 Dec after PR #47 (A/C plain DSCR 1.3333 -> 3.3333): A pass 2 91 -> 92 pts, thin-file 81 -> 84 pts, no grade changes, B unchanged (`spike_verdicts.md`) |
| R2 browser confirmation | DONE (1 Dec) | Chrome 158.0.8127.37 headless via DevTools: login, 3 cases, proxy, case B blocked, case C text-only, HMR 218 ms without reload, sign-out; `spike_verdicts.md` |
| Week-1 report | DONE, final (Fri 4 Dec) | `docs/architecture/api/WEEK1_REPORT.md`: 12 sections, every number from a command run on 4 Dec, `make doctor` output included |

## Assumptions recorded (section 19 questions not yet answered)
- Browser for testing: Google Chrome 158.0.8127.37 (Edge 158 also installed), recorded 1 Dec.
- UI theme: default clean neutral light theme with high contrast, until Rishith says otherwise.
- Ports 5173 and 8000: free on this machine (checked 1 Dec, nothing listening).

## Decisions still owed by Nikhil: defaults in use (ASSUMPTION until he answers)
| Item | ASSUMPTION used |
|---|---|
| Lifecycle function signatures | ANSWERED: synchronous, one `get_review_packet` (store merged 2 Dec); wired 3 Dec |
| Owner of lockout counters | ANSWERED (night build, 27 Dec): the database on the store (migration 0012, `store/repos/auth_state.py`); memory only for the DEV ONLY services |
| Writer of login/logout audit events | ANSWERED: `lifecycle.audit_auth_event`, called through `record_audit` |
| Answering an objection does not bump `case_version` in the store | adapter follows the store; question with request 5g (OPEN) |
| New codes `E-API-008`, `E-DEC-005` | kept, marked "requested" in CCR-004 |
| Analysts may start a run | no, since 26 Dec 2026 (decision 113): an analyst can only look |
| Compose env for `api`, CODEOWNERS lines, `api:`/`scoring:` in `config/app.yaml`, web checks in make/CI | requests #1 and #4 DONE, #2 applied, #3 OPEN (`REQUESTS_TO_NIKHIL.md`) |

## Known limitations recorded from review
- R-1: 5 failed logins lock a (username, client IP) pair for 15 minutes (`E-AUTH-005`); a presenter who mistypes can lock
  themselves out. Recovery in dev: restart the API (also generates new dev passwords). DONE: written into
  `docs/demo/DEMO_SCRIPT.md` (lockout warning) and `docs/setup/SETUP.md` section 7.
- R-2: DONE (1 Dec): `npm run build` is `tsc --noEmit -p tsconfig.json && vite build`; `web/dist` git-ignored.
- R-3: run tests only inside the dev container (Python 3.12); on Python 3.13 the OpenAPI snapshot test fails because the
  422 reason phrase changed. Noted in `tests/api/test_openapi_contract.py`; SETUP troubleshooting (PLANNED).
- R-4: DONE by Nikhil (request #4): `make web-check` in the Makefile and in `.github/workflows/ci.yml`.
- The decision probes in `test_decisions.py` test the DEV stand-in: they prove the API contract only. Since 3 Dec the real
  guarantee is tested through the API in `test_lifecycle_services.py` (store transaction, `finalize_decision`). The worker
  is still simulated there (TEST ONLY helper), so no test yet covers a run the real worker completed.

## Review log
| Date | Event | Commit |
|---|---|---|
| 2026-12-04 | Batch C (`feat/rishith-freeze-adapters-and-report`, from `integration` `36a09a3`, contracts 1.0.0 frozen): adapter and stub checked against 1.0.0 (T-SCR-99, T-CR-07), OpenAPI snapshot and `schema.d.ts` rebuilt on purpose (no diff), slides v5, final demo script, STATUS and Week 1 report; `make doctor` ALL PINNED PACKAGES MATCH. `make check` 2162 passed on the fresh branch, 2164 after the two new tests; owners' slide corrections (Saket, slide 6) | PR #69 |
| 2026-12-04 | Batch B (`feat/rishith-week1-slides-and-checks`, from `integration` `52115ee`, contracts 0.2.6): deck rebuilt against the outline (8 slides), OCR confidence wording (D.2, T-UI-15), web types for 0.2.6, store-mode applicant/amount line in SETUP 7b; audit of the Week-1 deliverables: the rest were already DONE. `make check` 2096 passed (baseline on the fresh branch also 2096) | PR #64 (merged) |
| 2026-12-04 | Contracts 0.2.5 and PR #39 (start_run guard) on `integration` (`41a2b5a`); adapted: applicant name tests, E-API-008 tests per status, RUN_STARTABLE equality test, E-API-009, error wording, web types and messages | PR #53 (merged) |
| 2026-12-03 | Contracts 0.2.3 merged into `integration` (PR #27, `be89d13`); synced (fast-forward). Adapted: `create_user` (5c), fact table A6-A9 + determinism test, design rows (item 34), web types + E-UPL/E-ING messages; request #8 (username-taken code) | PR #29 (merged) |
| 2026-12-03 | Step 2 (Nikhil's Thu plan): contract enums + audits in services (`e74affe`), `LifecycleServices` + 22 real-SQLite tests (`ac13cf2`), docs and requests #5/#6 | PR #24 (merged) |
| 2026-12-01 | PR (8 commits, `b9663db`..`2a30987`) reviewed by Nikhil: approved to merge into `integration`; notes R-1 to R-4 recorded | `2a30987` (head reviewed) |
| 2026-12-02 | contracts 0.2.2 + store merged into `integration` (PR #13, `a449ae8`); synced (fast-forward). Per Nikhil: API mirrors E-DEC-006/007 (and E-DEC-002 = any open objection), decision router maps `store.decisions` refusals to catalogue codes, DEV mimic follows the store's order; `Objection.raised_by` needs no change (the API builds no contract `Objection`) | PR #15 (merged) |
| 2026-12-02 | contracts v0.1 merged into `integration` (PR #7, `2bcf6c5`); branch synced on Nikhil's request (`c8fd3c4`), `make check` 798 passed; gap list written | `c8fd3c4` (sync merge) |
| 2026-12-01 | PR #4 merged into `integration` by Nikhil (`a0e904e`); branch synced with `git merge origin/integration` (brings Sathwik's PR #3); `make check` and web checks rerun green | `bb317d2` (sync merge) |
