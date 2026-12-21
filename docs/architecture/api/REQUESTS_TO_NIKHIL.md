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
(`SAAKSHYA_ENV: dev` in `environment` still wins over `.env`.) Status: DONE (seen in `docker/docker-compose.yml` on
Thu 3 Dec: `env_file: ../.env`, `required: false`).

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
Status: applied (the `dev_services.py` line is in `.github/CODEOWNERS`, seen 3 Dec). One more line for the new file (3 Dec):
`/src/saakshya/api/lifecycle_services.py   @Rishith1705`. OPEN for that line.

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
Status: DONE (seen 3 Dec: `make web-check` in the Makefile, `run: make web-check` in `.github/workflows/ci.yml`).

## 5. `store/lifecycle.py`: reads and guards the API adapter needs (raised Thu 3 Dec, Step 2)
Reason: `src/saakshya/api/lifecycle_services.py` (the real `Services`) uses only `store.lifecycle`, `StoreCaseReader` and
the users/audit repositories. Where the store has no function yet, the adapter works around it (noted below) and the UI
shows less. Nothing is blocked; each item removes a workaround. Exact proposed signatures:

| # | Proposed signature | Why | Workaround in the adapter today |
|---|---|---|---|
| 5a | `get_applicant_name(conn, case_id: CaseId) -> str \| None` (or `CaseRecord.applicant_name`, a contract change, CCR-004 A10) | `cases.applicant_name` is stored but `CaseRecord` does not carry it, so the case list cannot show the applicant | `applicant_label` is null; UI shows "—" |
| 5b | `list_cases(conn, *, status: CaseStatus \| None = None, limit: int = 100, offset: int = 0) -> tuple[CaseRecord, ...]` and `count_cases(conn, *, status: CaseStatus \| None = None) -> int` | the case list filters by status (e.g. AWAITING_APPROVAL = pending review) and shows a total | pages through all cases 500 at a time, filters and counts in Python |
| 5c | `create_user(conn, clock, *, username: str, password_hash: str, role: Role, created_by: str \| None, request_id: str) -> str` (returns `user_id`; writes a `USER_CREATED` audit event, which needs a new `AuditAction` member) | users can only be inserted with `repos.users.insert_user`, which writes no audit; outside dev there is no way to create the first officer | dev only: `seed_dev_users` inserts officer1/analyst1/admin1 through `insert_user` (DEV ONLY, no audit) |
| 5d | `start_run` raises `RunNotStartableError(ValueError)` inside its transaction when the status is not one of DRAFT, UPLOADED, SENT_BACK, AGENT_FAILED, NEEDS_DOCS, INTERRUPTED | `start_run` has no state guard: it would queue a second job for a QUEUED/RUNNING case | the API checks the status first (E-API-008), but two concurrent requests can both pass that check; the adapter would map `RunNotStartableError` to E-API-008 |
| 5e | `list_status_history(conn, case_id: CaseId) -> tuple[tuple[CaseStatus, datetime], ...]` (needs the history stored, e.g. a status column on `CASE_STATUS_CHANGED` events or a small table) | the case page shows the status timeline | shows only DRAFT at creation and the current status |
| 5f | `list_audit(conn, case_id=None, *, action: AuditAction \| None = None, limit: int = 100, offset: int = 0)` and `count_audit(conn, case_id=None, *, action: AuditAction \| None = None) -> int` | the audit page filters by action and pages with a total; `/audit/verify` reports how many events were checked | filters the newest 10 000 events in Python; counts rows with `repos.audit_log.all_rows_in_order` |
| 5g | `answer_objection(conn, clock, *, case_id: CaseId, objection_id, ...)`: check inside the transaction that the objection belongs to the case's current run, and put `case_id` and `run_no` on the `OBJECTION_ANSWERED` audit event | today it takes only the objection id, and its audit event has no `case_id`, so `/audit?case_id=` does not show answers | the adapter checks case and run through `StoreCaseReader` before calling it |

Question with 5g: answering an objection does not bump `case_version` in the store (the DEV stand-in did). Intended? A
decision built before the answer then still matches; E-DEC-007 still forces a reason. The adapter follows the store.
Status: OPEN for 5b, 5e, 5f, 5g (fallbacks above kept until each lands; checked against `store/lifecycle.py` Fri 4 Dec).
**5c DONE** (contracts 0.2.3, `store.lifecycle.create_user`, seen Thu 3 Dec 2026): `LifecycleServices.create_user` calls it;
`seed_dev_users` (DEV ONLY) creates admin1 first as the bootstrap user (`created_by` None) and the others with admin1 as
creator, so every dev user has a USER_CREATED audit event. `DuplicateUsernameError` -> E-API-009 since contracts 0.2.5 (see
#8); `CreatedByRequiredError` -> E-SYS-001 (a caller bug: only the bootstrap user has no creator). Tests T-API-106, 108, 109.
**5a DONE** (contracts 0.2.5, `CaseRecord.applicant_name`, CCR-005 item 2, seen Fri 4 Dec 2026): the case list and detail
show it as `applicant_label`, plain text only. Tests T-API-92, T-API-113 (markup returned unchanged) and T-UI-12 (rendered
as text, no element created).
**5d DONE** (PR #39, `store.lifecycle.RunNotStartableError`, seen Fri 4 Dec 2026): the adapter maps it to E-API-008 and
keeps its own status check only for the precise error. Tests T-API-110 (second start refused for QUEUED, RUNNING,
AWAITING_APPROVAL, APPROVED, REJECTED; still one job), T-API-111 (with the API check opened, the store still refuses) and
T-API-112 (`api.deps.RUN_STARTABLE` equals `store.lifecycle.RUN_STARTABLE`), all in `tests/api/test_lifecycle_services.py`.

## 6. `.env.example`: the two new API variables
Reason: the API now reads `SAAKSHYA_SERVICES` and `SAAKSHYA_DB_PATH` (`api/deps.py`, `ApiSettings.from_env`). Proposed lines
after `SAAKSHYA_DEMO_DATA=0`:
```
# Which services back the API: store (real SQLite store, any env), dev (DEV ONLY demo data), or empty (none).
SAAKSHYA_SERVICES=
# SQLite file for SAAKSHYA_SERVICES=store, relative to the repo root inside the container (data/ is git-ignored).
SAAKSHYA_DB_PATH=data/dev-store.db
```
Status: OPEN. Until then: `-e SAAKSHYA_SERVICES=store -e SAAKSHYA_DB_PATH=data/dev-store.db` (`docs/setup/SETUP.md` 7b).

## 7. `synthetic/scenarios/circular.py`: give scenario B the non-bank documents A has (raised Thu 3 Dec, Step 3)
Reason: the R4 rerun (`spike_verdicts.md`, 3 Dec) shows `B_circular` and `B_circular_single_account` contain bank statements
only. The scorecard then has data for 60 % of the points (minimum 70 %) and answers INCONCLUSIVE before any fraud cap applies,
so the demo cannot show "strong applicant, capped by circular trading". Proposed: build B's applicant with the same bureau
report, loan application, financial statements, KYC pack and Udyam record generators A uses (same seed rules), keeping the
planted cycle unchanged. Also please confirm the severity the B label expects (`min_severity: HIGH` today; the Step 3 plan says
CRITICAL): HIGH caps the grade at D, CRITICAL at E. Status: OPEN; nothing in the API or scorecard is changed for it.

## 8. `contracts/errors.py`: a code for "username already taken" (raised Thu 3 Dec, after 0.2.3; before the v1.0 freeze)
Reason: `create_user` raises `DuplicateUsernameError`. No existing E-API code fits well: E-API-003 is the idempotency conflict
and E-API-008 is "action not allowed in this state". Today the adapter returns E-API-002 (422, validation failed) with
`fields: body.username`, which is honest but not specific. Proposed: `E-API-009`, HTTP 409, `retryable=False`,
`message_key="api.username_taken"`, used only by the admin user-creation path (not built yet; only admins call it, so it reveals
nothing to an anonymous caller). Then `api/errors.py` and the `ErrorCode` literal mirror it (T-API-28/29). Status: DONE
(accepted in CCR-005 item 5, contracts 0.2.5). `LifecycleServices.create_user` raises E-API-009 since Fri 4 Dec (T-API-109).

## 9. Upload API: a place for what the officer states about a bank statement (raised Mon 21 Dec 2026, W3-RS-03, R-HK-13)
Reason: `BankSlot`, `SlotStatementContexts` and the `document_slots` table are merged (#270), but nothing in `src/` writes the
table or uses the provider, and `POST /api/v1/uploads` refuses an extra field (`CreateUploadRequest` has `extra="forbid"`). So
the upload screen has nowhere to send role, account type, holder and IFSC, and the worker refuses every uploaded bank
statement with E-ING-010 (run on 21 Dec, `docs/demo/w3-upload-api/`). `routers/uploads.py` and `ingestion/` are Hansika's, so
nothing is changed here. Smallest change, no change under `contracts/` or `config/`, and no new migration expected:
1. `routers/uploads.py`: `CreateUploadRequest` gets an optional `bank_slot` with `role`, `account_type`, `holder` and
   `bank_ifsc`, checked with `BankSlot.parse`. Required for a BANK_STATEMENT, refused for any other slot; a bad value is the
   existing E-API-002 with the field name, never the typed value.
2. `ingestion/upload` and its store adapter: the session keeps the slot, and registering the document writes one
   `document_slots` row.
3. `orchestrator/ingestion_wiring.py`: the live worker uses `SlotStatementContexts` over that table instead of
   `NoStatementContexts`.
Then Rishith adds the fields to the screen: role (APPLICANT, PROMOTER, RELATED_ENTITY, OTHER) and account type (CURRENT,
SAVINGS, CC, OD, OTHER) as dropdowns, holder and IFSC as text fields. Status: OPEN, needs Hansika (1 to 3) and a go from Nikhil.
