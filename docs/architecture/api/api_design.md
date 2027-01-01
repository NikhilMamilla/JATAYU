# Saakshya API design note (v1, Tue 1 Dec 2026)
Owner: Rishith. Scope: the HTTP API in `src/saakshya/api/` (cases, decisions, audit, login). Hansika's upload and evidence
routers plug into the same app factory and follow the same rules. Status of each item: `docs/architecture/api/STATUS.md`.
Everything described as "built" below exists in code and is covered by the tests named in section 9; everything else is marked PLANNED.

## 1. Principles
1. **Thin routers.** A router validates input, checks the caller's role, and calls one `Services` method. No business rule
   (binding check, objection blocking, status transitions) is decided in a router.
2. **Every mutation goes through the services layer**: Nikhil's lifecycle functions from Week 2; until then the DEV ONLY
   in-memory services (`dev_services.py`), which only *mimic* the store invariant and say so.
3. **The store is the authority.** The API's role checks are a convenience layer; the store re-checks role, binding values
   and objections inside its transaction (HA-3, D7, D8). The API never relies on the UI either.
4. **Every response is typed** (pydantic, `extra="forbid"`, frozen, no `float`). Money is integer paise on the wire.
5. **One error shape** for every failure; no stack traces, secrets, raw exception text or document content in errors.
6. **Documents are data.** Document- or LLM-derived text is returned as a plain string and marked `x-untrusted` in the
   OpenAPI schema; the UI renders it as text. Nothing in the API interprets or executes document text.
7. **Fail closed.** No services configured -> 503; anything unexpected -> 500 with a generic envelope; no secret outside dev -> refuse to start.
8. **No money movement exists.** No endpoint, field, enum value or label is named or behaves like disburse / payout / release
   funds. `APPROVE` means "approve for sanction" and produces a DRAFT sanction record only. A test scans the OpenAPI document.

## 2. Endpoint catalogue (prefix `/api/v1`)
Roles: O = officer, A = analyst, D = admin. "Idem" = `Idempotency-Key` header required.

| Method | Path | Roles | Request | Response | Idem | Errors | Week-1 state |
|---|---|---|---|---|---|---|---|
| GET | `/health` | none | - | `HealthResponse` | - | - | built |
| GET | `/ready` | none | - | `ReadyResponse` | - | E-SYS-002 | built |
| POST | `/auth/login` | none | `LoginRequest` | `TokenResponse` | - | E-AUTH-001/005, E-API-002 | built |
| GET | `/auth/me` | O A D | - | `UserView` | - | E-AUTH-002/004/006 | built |
| POST | `/auth/logout` | O A D | - | 204 | - | E-AUTH-* | built (revokes the token id in the database; in memory on the dev services) |
| GET | `/cases?status=&page=&page_size=` | O A D | - | `CaseListResponse` | - | E-API-002 | built (dev services) |
| GET | `/cases/{case_id}` | O A D | - | `CaseDetail` | - | E-API-005 | built (dev services) |
| GET | `/cases/{case_id}/review` | O A D | - | `ReviewPacket` | - | E-API-005, E-API-008 | built (dev services) |
| GET | `/cases/{case_id}/certificate` | O D | - | `CertificateView` | - | E-API-005, E-API-008 | built (store only; the dev stand-in has none); read only; an integrity check of the latest decision: the stored loan, memo, audit log and approver are each a match or not; not a signature; 409 when the case has no decision |
| GET | `/cases/{case_id}/evidence/{ev_id}` | O A D | - | `EvidenceView` | - | E-API-002, E-API-005 | built (store and dev services); read only; an unknown id or another case's id is 404, never a cross-case read |
| POST | `/cases` | O D | `CreateCaseRequest` | 201 `CaseDetail` | yes | E-API-003/007 | stub-backed |
| POST | `/cases/{case_id}/runs` | O D | - | 202 `RunStarted` | yes | E-API-005/008 | stub-backed (no worker in dev) |
| POST | `/cases/{case_id}/objections/{objection_id}/answer` | O D | `AnswerObjectionRequest` | `ObjectionView` | yes | E-DEC-005, E-API-005/008 | stub-backed |
| POST | `/cases/{case_id}/decision` | O D | `DecisionRequestBody` | `DecisionView` | yes | E-DEC-001/002/003/004, E-API-008 | stub-backed |
| GET | `/audit?case_id=&action=&page=&page_size=` | O D | - | `AuditListResponse` | - | E-AUTH-003 | built (dev chain) |
| GET | `/audit/verify` | D | - | `AuditVerifyResponse` | - | E-AUTH-003 | built (dev chain) |
| * | `/uploads/*`, `/evidence/*` | per Hansika | | | | | PLANNED (Hansika, Week 2); auto-included when the modules exist |
| | comments, audit export, user admin | | | | | | PLANNED (Week 2+) |

The **review packet** carries the four binding values (`case_version`, `run_no`, `proposal_hash`, `cam_hash`), the proposal
with scenarios, the CAM sentences with evidence ids and status, objections with class/status/answers, policy results, metrics,
findings with evidence ids, and a `blocking` summary (`blocked`, `open_hard`, `open_critical`, `reasons`) **computed by the
services layer**, never by the API or the UI.

A `CIRCULAR_TRADING` finding in the packet has a `money_circle`. Its `other_sets_fit` is `true` when other payments also fit the
circle, `false` when all were counted and none does, and `null` when that is not known. Say something only when it is `true`.

The **decision body** has no user field: the decider is the authenticated caller. `extra="forbid"` turns an attempt to send
`decided_by` into a 422.

## 3. Authentication and authorisation (decided by spike R1)
- `POST /auth/login` with username (1-64 chars `[A-Za-z0-9._-]`, case-insensitive) and password (1-128 chars).
- **Same answer for every failure**: unknown user, wrong password, disabled account and a password over bcrypt's 72-byte limit
  all return `401 E-AUTH-001` with identical bodies (test T-AUTH-03/04). Unknown or disabled users still cost one bcrypt check
  against a dummy hash, so timing does not reveal which usernames exist (R1: 184 ms vs 184 ms; without it 0 ms vs 184 ms).
- **bcrypt cost 13** (~374 ms on the reference laptop, R1). Tests use cost 4. Hashes never leave the services layer and are never logged.
- **Lockout**: 5 consecutive failures per (username, client IP) lock that pair for 15 minutes (`429 E-AUTH-005`, retryable),
  even for the correct password; success resets the counter. In memory: counters reset on restart; Stage 3 needs a
  store-backed limiter. The lockout is per IP so an attacker cannot lock a real officer out from another machine.
- **Lockout per address**: a second counter per client IP, across all names, locks that address for 15 minutes after
  10 times the per-name limit (50 failures by default), with the same `429 E-AUTH-005`, so the answer tells nothing
  about names. A success clears only the name counter; an address counter untouched for 15 minutes is dropped.
  Kept in the same `login_failures` table, as a SHA-256 hash. People behind one shared address share the 50.
- **Tokens**: HS256 JWT (PyJWT 2.15.1), claims `sub` (user id), `role`, `iat`, `exp`, `jti`; lifetime 60 minutes; decoded with
  `algorithms=["HS256"]`, required `exp,iat,sub,jti`, `leeway=0`. Expired -> `E-AUTH-002`; any other `jwt.PyJWTError` -> `E-AUTH-004`
  (catching `PyJWTError`, not `InvalidTokenError`, because `InvalidKeyError` sits outside the latter: R1).
- **Secret**: `SAAKSHYA_AUTH_SECRET`, at least 32 bytes (the settings refuse shorter; PyJWT only warns). Missing outside dev ->
  the app refuses to start. Missing in dev -> random 48 bytes at start with a warning (the secret itself is never logged; tokens die on restart).
- **Role re-check on every request**: the user is re-read from the users store for every authenticated request; a demoted or
  disabled user cannot act with an old token (`403 E-AUTH-006` for disabled). The token's role claim is informational only.
- **Logout**: revokes the token's `jti` until its expiry and writes `AUTH_LOGOUT`. On the store the id and the sign-in
  counters are kept in the database (`revoked_tokens`, `login_failures`, migration 0012), so a restart keeps a logout and a
  lock; the counter key is a SHA-256 of the user name and the client address, never the name. If those tables cannot be
  read the request gets 503 E-SYS-002 (fail closed). The DEV ONLY in-memory services keep both in memory. Refresh tokens:
  PLANNED (not Week 1).
- **Roles**: officer and admin may create cases, upload papers, start runs, answer objections, write to the customer and decide. An
  analyst can only look and ask questions; every action that changes something refuses one (decision 113). Only admin may verify
  the audit chain; officers and admins may read the audit trail. Wrong role -> `403 E-AUTH-003` (the store's own check is `E-DEC-003`).
- **Token storage in the browser**: decided in the web design note (in memory with a `sessionStorage` mirror).

## 4. Error envelope
```json
{"error": {"code": "E-DEC-001", "message": "The case changed since you opened it. Reload and review again.",
           "retryable": false, "request_id": "4f0c...", "details": {"fields": "case_version"}}}
```
- `details` is `dict[str, str]` and only carries safe structured hints (field names, counts, the case status). Never raw values the
  user submitted, never hashes of other cases, never exception text.
- Validation errors list field locations only (`body.reason_text`), never the submitted values (T-API-09).
- 404 / 405 / 413 / 422 / 429 / 500 / 503 all use the envelope; unhandled exceptions are caught by the request-context middleware,
  logged with request id, method and path only, and returned as `500 E-SYS-001` (T-API-12).
- The code table in `errors.py` is LOCAL until the contracts error catalogue exists (CCR-004 item 5):

| Code | HTTP | Retryable | Meaning |
|---|---|---|---|
| E-AUTH-001 | 401 | no | bad credentials (any login failure) |
| E-AUTH-002 | 401 | no | token expired |
| E-AUTH-003 | 403 | no | role not allowed |
| E-AUTH-004 | 401 | no | token missing, malformed, forged, revoked, or user unknown |
| E-AUTH-005 | 429 | yes | login locked |
| E-AUTH-006 | 403 | no | account disabled |
| E-API-001 | 413 | no | body too large |
| E-API-002 | 422 | no | validation failed |
| E-API-003 | 409 | no | idempotency key reused with a different request |
| E-API-004 | 429 | yes | rate limited (reserved; no general rate limiter in Week 1) |
| E-API-005 | 404 | no | not found |
| E-API-006 | 405 | no | method not allowed |
| E-API-007 | 428 | no | Idempotency-Key header missing |
| E-API-008 | 409 | no | action not allowed in the case's current state (**new**, added to CCR-004) |
| E-DEC-001 | 409 | no | stale binding values |
| E-DEC-002 | 409 | no | an OPEN objection (any severity) blocks APPROVE (contracts 0.2.2) |
| E-DEC-003 | 403 | no | wrong role (store) |
| E-DEC-004 | 409 | no | decision key reused with a different decision |
| E-DEC-005 | 409 | no | objection cannot be answered (HARD, or not OPEN) (accepted into the catalogue) |
| E-DEC-006 | 409 | no | a FAIL or UNKNOWN HARD policy result blocks APPROVE (contracts 0.2.2) |
| E-DEC-007 | 409 | no | APPROVE after a cleared OVERRIDABLE objection requires `reason_text` (contracts 0.2.2) |
| E-DEC-008 | 403 | no | APPROVE by the person who opened the case (contracts 1.7.0, CCR-012) |
Since contracts 0.2.2 this table **mirrors** `contracts.errors.ERROR_CATALOGUE` (same codes, statuses, retryable flags;
test T-API-29). Store refusals (`store.decisions.*Error`) are mapped to these codes in the decision router
(`STORE_DECISION_ERRORS`, T-API-80/81); the API never re-implements the store's checks.
| E-SYS-001 | 500 | yes | unexpected server error |
| E-SYS-002 | 503 | yes | services not configured or not ready |

## 5. Idempotency and concurrency
- `Idempotency-Key` is **required** on `POST /cases`, `/runs`, `/answer` and `/decision`: missing -> `428 E-API-007`; not 16-64
  chars of `[A-Za-z0-9-]` -> `422 E-API-002` (a UUID fits).
- Same caller + same endpoint scope + same key + same request -> the original result is returned and the action is **not** repeated
  (T-API-39, T-API-58). Same key + different request -> `409 E-API-003` (`E-DEC-004` for decisions).
- Only successful results are stored, so a refused request can be retried with the same key after the cause is fixed.
- Store: in memory, 24 h TTL, bounded to 10 000 entries, one lock (one API process in the PoC). The authoritative
  `UNIQUE(idempotency key)` for decisions lives in the store.
- Optimistic concurrency: decisions carry `case_version` + `run_no` + both hashes; any change to the case (an objection answered,
  a new run) increments `case_version`, so a decision made on an older screen is refused with `E-DEC-001` and the UI reloads.
  `If-Match` on other mutations: PLANNED if needed.

## 6. Security measures (built unless marked)
| Measure | Where |
|---|---|
| Body limit 1 MB (Content-Length and streamed), 413 `E-API-001`; upload routes exempt (Hansika enforces her own) | `RequestContextMiddleware` |
| `X-Request-ID` on every response (well-formed client id echoed, otherwise generated) | middleware |
| `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`, `X-Frame-Options: DENY` on every response | middleware |
| OpenAPI and `/docs` only when `SAAKSHYA_ENV=dev`; a missing `SAAKSHYA_ENV` counts as NOT dev | `create_app` |
| Demo data only in dev (settings refuse otherwise); DEV ONLY module imported only in demo mode | `ApiSettings`, `create_app` |
| No CORS at all (the Vite dev proxy gives one origin) | by omission; PLANNED only if ever needed, exact origin only |
| Path ids restricted to `[A-Za-z0-9-]{1,64}` | routers |
| PII never logged: log lines carry ids, codes and paths only; failed-login audit stores a username hash prefix, never the raw name | auth router, `structlog` calls |
| Constant-time password checks (bcrypt) and HMAC signature checks (PyJWT) | auth |
| No `eval`, no shell, no YAML loading in the API | review |
| Content-Security-Policy on every API response: `default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'` (not on the dev-only `/docs` page) | `api/app.py`, T-API-04b/04c |
| Content-Security-Policy for the page itself | PLANNED: it belongs on the server that sends `index.html`. In the demo that is the Vite dev server, which needs inline script, so it waits for the built UI to be served |
| General rate limiting (`E-API-004`) | PLANNED (only login lockout in Week 1) |
| HTTPS | out of scope for the local PoC |

## 7. Read-only data access and untrusted text
The API reads only through `Services` read methods. Fields typed `UntrustedText` (applicant label, CAM sentence text, objection and
finding text, objection answers) carry `x-untrusted: true` in the OpenAPI schema (T-API-37); case C's packet deliberately contains
`<script>` text so the UI test can prove it renders as text (T-API-36). Evidence excerpts (Hansika, Week 2) must be length-limited.

## 8. Services protocol (`api/deps.py`)
`is_ready`, `get_user_by_username`, `get_user_by_id`, `record_audit` (login, logout and verify events only), `list_cases`,
`get_case`, `get_review_packet`, `create_case`, `start_run`, `answer_objection`, `submit_decision`, `list_audit`,
`verify_audit_chain`. The four writes audit themselves, in the same transaction as the change (the store does this; the dev
stand-in mimics it), so the routers never write audit for them. Implementations raise `ApiError(code)` for expected refusals;
`store.decisions` refusals pass through and `routers/decisions.py` maps them. FastAPI dependencies provide the services (503
when none), the current user, the clock, the request id and the client IP.

Two implementations (updated Thu 3 Dec):
| `SAAKSHYA_SERVICES` | Class | Where allowed | Data |
|---|---|---|---|
| `store` | `lifecycle_services.LifecycleServices` (real) | any env; needs `SAAKSHYA_DB_PATH` | the SQLite store via `store.lifecycle` |
| `dev` (also implied by `SAAKSHYA_DEMO_DATA=1`) | `dev_services.DevServices` (DEV ONLY STUB) | `SAAKSHYA_ENV=dev` only, else refuses to start | 3 synthetic in-memory cases |
| unset | none | any | data endpoints 503 |

Adapter mapping (`LifecycleServices`): `create_case` -> `lifecycle.create_case`; `start_run` -> `lifecycle.start_run` (enqueues
one job; the API never runs agents); `get_review_packet` -> `lifecycle.get_review_packet`; `answer_objection` ->
`lifecycle.answer_objection` after checking through `StoreCaseReader` that the objection belongs to this case's current run;
`submit_decision` -> `lifecycle.submit_decision` -> `store.decisions.finalize_decision`; `record_audit` ->
`lifecycle.audit_auth_event`; `verify_audit_chain` -> `lifecycle.verify_audit_chain`. Gaps the adapter fills by itself until the
store has them are request #5 in `REQUESTS_TO_NIKHIL.md`.

## 9. Failure table
| # | Cause | Detection | Response | Audit / log | Test |
|---|---|---|---|---|---|
| 1 | Wrong password | bcrypt check false | 401 E-AUTH-001 | AUTH_LOGIN_FAILED (user id, name hash) | T-AUTH-03 |
| 2 | Unknown user | lookup None, dummy bcrypt | 401 E-AUTH-001, same body and timing | AUTH_LOGIN_FAILED (no user id) | T-AUTH-03, R1 |
| 3 | Disabled user logs in | flag | 401 E-AUTH-001 (no hint) | AUTH_LOGIN_FAILED | T-AUTH-03 |
| 4 | Password > 72 bytes | byte length | 401 E-AUTH-001, not a crash | AUTH_LOGIN_FAILED | T-AUTH-04 |
| 5 | Empty / malformed login body | pydantic | 422 E-API-002 (field names only) | - | T-AUTH-05 |
| 6 | Brute force on one account | counter per username+IP | 429 E-AUTH-005 for 15 min | AUTH_LOCKED_OUT | T-AUTH-06/07 |
| 6a | A few guesses on many names from one address | counter per IP across all names, 10x the limit | 429 E-AUTH-005 for 15 min, same answer as a locked name | AUTH_LOCKED_OUT | T-AUTH-45/47/48 |
| 7 | Lockout used to block a real user from elsewhere | key includes IP | other IPs unaffected | - | T-AUTH-46 (a locked address does not lock another address); T-AUTH-09 tests other users |
| 8 | Missing / malformed Authorization | bearer parse | 401 E-AUTH-004 | - | T-AUTH-12, T-API-30 |
| 9 | Expired token | PyJWT exp, leeway 0 | 401 E-AUTH-002 | - | T-AUTH-13 |
| 10 | `alg: none` token | algorithms=["HS256"] | 401 E-AUTH-004 | - | T-AUTH-14 |
| 11 | Token signed with another secret / HS384 / RS256 header | signature / algorithm check | 401 E-AUTH-004 | - | T-AUTH-15, R1 |
| 12 | Payload edited (role -> admin) | signature | 401 E-AUTH-004 | - | T-AUTH-16 |
| 13 | Token used after logout | jti revoked | 401 E-AUTH-004 | AUTH_LOGOUT | T-AUTH-17 |
| 14 | User demoted while holding a token | role re-read per request | acts with new role | - | T-AUTH-18 |
| 15 | User disabled while holding a token | flag re-read | 403 E-AUTH-006 | - | T-AUTH-19 |
| 16 | Secret missing outside dev | startup check | process refuses to start | - | T-AUTH-22 |
| 17 | Secret too short | settings validator | refuses to start | - | T-AUTH-21 |
| 18 | Demo data enabled outside dev | settings validator | refuses to start | - | T-API-19 |
| 19 | Analyst tries to create, upload, start, answer, decide or change anything else | require_role | 403 E-AUTH-003 | - | T-API-52, `tests/api/test_analyst_only_looks.py` (reads every address from the app itself) |
| 20 | Body names a different decider | extra="forbid" | 422 E-API-002 | - | T-API-51 |
| 21 | Officer approves on a stale screen (any of 4 binding values) | services compare | 409 E-DEC-001 + field names | DECISION_REFUSED | T-API-53 |
| 22 | Approve with any OPEN objection | blocking summary | 409 E-DEC-002 + counts | DECISION_REFUSED | T-API-54, T-API-56, T-API-65 |
| 22b | Approve with a FAIL/UNKNOWN HARD policy result (no open objection) | policy results | 409 E-DEC-006 + rule ids | DECISION_REFUSED | T-API-64 |
| 22c | Approve after an answered OVERRIDABLE objection, no reason | answered objections | 409 E-DEC-007 | DECISION_REFUSED | T-API-63 |
| 22d | The real store refuses (any `store.decisions` error) | router mapping | catalogue code, store message never shown | store audits | T-API-80/81 |
| 23 | Officer tries to answer a HARD objection | class check | 409 E-DEC-005 | - | T-API-55 |
| 24 | Answer makes earlier screens stale | DEV stand-in: case_version++; the store does NOT bump case_version on an answer (question in request #5) | DEV: later approve on old view -> E-DEC-001; store: approve on old view is checked by E-DEC-007 (reason required after a cleared objection) | OBJECTION_ANSWERED | T-API-56 (DEV), T-API-95 (store) |
| 25 | Reject / send back without a reason | services check | 422 E-API-002 | DECISION_REFUSED | T-API-54 |
| 26 | Double click on Approve (same key) | idempotency store | original result, one decision | one DECISION_ACCEPTED | T-API-58 |
| 27 | Same key, different decision | fingerprint | 409 E-DEC-004 | - | T-API-58 |
| 28 | Second decision on a decided case | status check | 409 E-API-008 | DECISION_REFUSED | T-API-59 |
| 29 | Write without Idempotency-Key | header check | 428 E-API-007 | - | T-API-38, T-API-60 |
| 30 | Invented decision kind ("DISBURSE") | enum | 422 E-API-002 | - | T-API-61 |
| 31 | Run started twice | status check | 409 E-API-008 | - | T-API-41 |
| 32 | Review packet before any run, or a run with no `LoanProposal` or `CamVersion` (R-RS-04, agreed Tue 8 Dec: the API names the reason, the worker does not hold the case) | services None | 409 E-API-008, `details` `reason` NO_REVIEW_PACKET and `missing` (RUN, or LOAN_PROPOSAL and/or CAM_VERSION); the UI says it in words and shows no Approve | - | T-API-42, T-API-124, T-API-125, T-API-126, T-UI-35 |
| 33 | Unknown case id / hostile id | lookup / path pattern | 404 E-API-005 / 422 | - | T-API-34 |
| 34 | Page size above maximum | page_window | 422 E-API-002 | - | T-API-33 |
| 35 | Body > 1 MB (declared or streamed) | middleware | 413 E-API-001 | - | T-API-14/15 |
| 36 | Malformed Content-Length | middleware | 422 E-API-002 | - | T-API-17 |
| 37 | Bug raises inside a route | middleware catch | 500 E-SYS-001, no detail | log with request id | T-API-12 |
| 38 | No services configured | dependency | 503 E-SYS-002 | - | T-API-03 |
| 39 | Document text contains `<script>` / instructions | typed as UntrustedText | returned verbatim as a string | - | T-API-36/37 |
| 40 | Audit chain tampered | hash recompute | `ok=false`, first broken seq | AUDIT_CHAIN_VERIFIED | T-API-73 |
| 41 | API contract drifts silently | OpenAPI snapshot | test fails | - | T-API-26 |
| 42 | Disbursal wording creeps into the API | OpenAPI scan | test fails | - | T-API-27 |
| 43 | Two officers decide at once | lock + binding + (store) UNIQUE | second gets E-DEC-001 or E-API-008 | DECISION_REFUSED | covered by T-API-59 path; true race test is Nikhil's (store) |
| 44 | API restarts | in-memory state lost | tokens of a dev random secret die; idempotency replay lost; lockouts and logouts are kept in the database (store only) | warning at start | lockouts and logouts: built (T-AUTH-30..41); the rest documented (Stage 3 items) |

## 10. Test plan and results (Tue 1 Dec)
Run: `make test-module M=api` (or `docker compose -f docker/docker-compose.yml run --rm dev pytest tests/api`).
Files: `test_app_skeleton.py` (T-API-01..25), `test_openapi_contract.py` (T-API-26/27), `test_auth.py` (T-AUTH-01..24),
`test_cases.py` (T-API-30..42), `test_decisions.py` (T-API-50..62), `test_audit.py` (T-API-70..73).
Result on 1 Dec: 114 passed in `tests/api` (coverage `saakshya.api` 96%), part of `make check` 323 passed. Re-checked against the
code on 1 Dec (review follow-up): the catalogue, auth design, envelope, idempotency and security rows describe what exists;
failure row 7 (per-IP lockout) is tested by T-AUTH-46 since R3. Not yet covered: end-to-end login timing through HTTP; a real concurrency race
(store-level, Nikhil).
Added Thu 3 Dec: `test_lifecycle_services.py` (T-API-90..107) runs the API on `LifecycleServices` over a real SQLite file. The
worker does not exist yet, so a TEST ONLY helper writes the proposal, CAM, objections and AWAITING_APPROVAL through the store
repositories; everything else goes through HTTP and `store.lifecycle`.

## 11. Open questions for Nikhil
1. ANSWERED (2 Dec, store merged): lifecycle functions are synchronous; one `get_review_packet` read.
2. ANSWERED (night build, 27 Dec): the store keeps the lockout counters and revoked token ids (migration 0012).
3. ANSWERED (2 Dec): `lifecycle.audit_auth_event` writes login/logout/verify events; the API calls it through `record_audit`.
4. New codes `E-API-008` (state conflict) and `E-DEC-005` (objection not answerable): accept into the catalogue?
5. Compose: pass `SAAKSHYA_AUTH_SECRET` and `SAAKSHYA_DEMO_DATA` to the `api` service (REQUESTS_TO_NIKHIL #1). Until then,
   demo mode starts with `docker compose -f docker/docker-compose.yml run --rm --use-aliases --service-ports -e SAAKSHYA_DEMO_DATA=1 api`
   (`--use-aliases` so the web container can reach it as `api`; `docs/setup/SETUP.md` section 7).
7. Review note R-1: 5 failures lock a (username, IP) pair for 15 minutes; documented with the dev recovery (restart the API) in
   SETUP and DEMO_SCRIPT. Should the store-backed limiter (Stage 3) offer an admin unlock instead?
6. Should `start_run` be allowed for analysts or only officers? **ANSWERED 26 Dec 2026 (decision 113): only officers and admins.
   An analyst can only look.** The same holds for creating a case.
