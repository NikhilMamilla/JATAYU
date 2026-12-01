# Rishith: Week 1 report (DRAFT 1, written Tue 1 Dec 2026; final after contracts v1.0, Sun 6 Dec)
Scope: API + login, React UI, Credit-Risk scorecard and identity checks, setup/demo docs. Branch `feat/rishith-api-ui-risk`.
Evidence for every line is in `docs/architecture/api/STATUS.md`. Data shown anywhere is synthetic; the API runs on DEV ONLY services.

## 1. Completed
- Environment: both images built, `make doctor` matches the team lock hash; `spikes/rishith/ENV.md`.
- CCR-004 (final from requester side, aligned with Sathwik's CCR-003).
- API design note; web design note; scorecard design note; Credit-Risk design note.
- SETUP guide v1 validated on a fresh clone; demo script outline; Week 1 slides v1 (PDF, draft).
- Spikes R1, R2 (browser check pending), R3, R4 (+ extension; fixtures rerun pending).
- Review notes R-1 to R-4 recorded and acted on (lockout documented, build script, Python 3.12 note, request #4).

## 2. Implemented (code that runs)
| Part | Works on | Evidence |
|---|---|---|
| API: 13 endpoints, envelope, middleware, idempotency, login/lockout/tokens | DEV ONLY in-memory services (stand-in for the store) | `src/saakshya/api/`; live container + fresh clone |
| React shell: login, protected routes, case list, case detail, banner, health footer | the API through the Vite proxy | `web/src/`; curl through 5173 |
| Scorecard: strict loader, validation, hash, engine, synthetic `scorecard_v1.yaml` | pure kernel | `src/saakshya/kernel/scoring/`, `config/scoring/` |
| Identity checks: PAN, GSTIN (structure only), Udyam, name matching | pure functions | `src/saakshya/agents/credit_risk/identity.py` |
Not real yet: store/lifecycle wiring, decision screen, evidence viewer, uploads, the Credit-Risk agent.

## 3. Tests (1 Dec, all inside the containers)
| Suite | Written | Executed | Passed | Failed | Skipped | Coverage |
|---|---|---|---|---|---|---|
| `tests/api` | 115 | 115 | 115 | 0 | 0 | `saakshya.api` 96 % |
| `tests/scoring` | 130 | 130 | 130 | 0 | 0 | `kernel.scoring` 96 % |
| `tests/credit_risk` | 75 | 75 | 75 | 0 | 0 | `identity.py` 99 % |
| `make check` (all repo tests, after syncing with `integration`, incl. Sathwik's finance tests) | 484 | 484 | 484 | 0 | 0 | |
| web vitest (8 files) | 47 | 47 | 47 | 0 | 0 | not measured |
Also: ruff, ruff format, mypy (strict for kernel), import-linter (5 contracts kept), `tsc --strict`, `npm audit` 0 vulnerabilities.

## 4. Spike results
- R1 auth: bcrypt cost 13 (374 ms), >72-byte passwords rejected cleanly, dummy check needed, catch `jwt.PyJWTError`. [spike_verdicts.md]
- R2 dev loop: proxy works, no polling needed on WSL2 Linux FS, Vite ready 437 ms; browser confirmation pending (Rishith).
- R3 OpenAPI to TS: generated types work; a schema change breaks `typecheck` as intended; `x-untrusted` not carried into TS.
- R4 scorecard: 18 synthetic profiles spread A3 B3 C3 D3 E4 INC2; two surprises sent for review (P12 70 % threshold; P14 inflated credits).

## 5. Contract changes requested
CCR-004 items 1-9 and 11 (RiskAssessment, BOOL unit, finding codes, review-packet fields, error codes incl. requested E-API-008 and
E-DEC-005, audit actions, config, interface needs, UntrustedText, CCR-003 alignment). **Nikhil's decisions: pending.**
v0.1 gap list: **BLOCKED** (contracts v0.1 not published as of 1 Dec 16:49 UTC).

## 6. Edge cases addressed (examples; full tables in the design notes)
Unknown user vs wrong password identical; >72-byte passwords; forged/expired/`alg:none` tokens; disabled or demoted users with old
tokens; stale approvals (all four binding values); double submit and idempotency conflicts; HARD objection answers refused;
oversized and streamed bodies; validation errors without echoing input; hidden `<script>` text rendered as text; YAML floats,
duplicate keys, gaps/overlaps; missing data never imputed; Unicode look-alike identifiers; same-initials and legal-form false friends.

## 7. Remaining work and Week 2 estimate
Week 1 remaining: v0.1 gap list; contracts v1.0 adaptation (incl. `ScoreResult` -> `RiskAssessment` adapter); regenerate OpenAPI
snapshot and TS types; Credit-Risk agent stub; R2 browser check; R4 rerun on fixtures; teammate run of SETUP; slides outline match,
member lines and screenshot; final report. Week 2 (estimate, not a commitment): lifecycle adapter for `Services` (2 days), decision
screen (2 days), evidence viewer with Hansika's endpoint (1 day), real Credit-Risk agent (2 days).

## 8. Risks and blockers
- BLOCKER: contracts v0.1/v1.0 not yet published (gap list, stub, adapters wait).
- RISK: the decision probes test the DEV stand-in; the real approval guarantee depends on Nikhil's store transaction.
- RISK: lockout during a live demo (R-1): documented recovery (restart API).
- RISK: web checks not in CI until request #4 is applied.

## 9. Integration status
Compatible with contracts: **none yet** (no contracts published). PR #4 (8 commits) merged into `integration` by Nikhil on 1 Dec
(`a0e904e`); branch synced with `integration` the same day (`bb317d2`), all checks green afterwards.
Lifecycle functions: not available yet.

## 10. Git status (1 Dec)
Branch `feat/rishith-api-ui-risk`. Merged: PR #4 (`b9663db`..`2a30987`). Next PR (batch A): `cab0eba`..HEAD
(`git log --oneline origin/integration..HEAD`), pushed by Rishith, base `integration`.

## 11. `make doctor`
`python 3.12.16`, `uv 0.11.32`, `tesseract 5.3.0`, `uv.lock sha256 1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e`,
`ALL PINNED PACKAGES MATCH` (1 Dec, again on the fresh clone).

## 12. What I need from others
- Nikhil: contracts v0.1/v1.0; lifecycle signatures; decisions on CCR-004; requests #1-#4; fixtures v0; the slides outline; merge of the open PR.
- Sathwik: answers to CCR-004 item 8 (MONTHLY_TURNOVER range value, BANK_TO_GST window, DSCR for debt-free); severity of GST_BANK_MISMATCH (R4 P14).
- Hansika: bureau/KYC/Udyam field names and F-kind evidence ids.
- Saket: grade-to-rate pricing keys; Challenger mapping of my finding codes; the "risk grade available" policy rule.
