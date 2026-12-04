# Rishith: Week 1 report (final, Fri 4 Dec 2026)
Scope: API + login, React officer UI, Credit-Risk scorecard, identity checks and agent stub, setup/demo docs, Week 1 slides.
Branch for this batch: `feat/rishith-freeze-adapters-and-report`, from `integration` `36a09a3` (contracts 1.0.0, tag
`contracts-v1.0`). Evidence for every line is in `docs/architecture/api/STATUS.md`. Every number below comes from a command run
on Fri 4 Dec 2026 inside the dev or web container, unless a line names another date. All data is SYNTHETIC.

**Read this first:** the 3 demo cases the API shows in dev come from DEV ONLY in-memory services, a stand-in for the store. The
real approval guarantee (one decision per run, binding values, blocking objections) comes from the store
(`store.lifecycle`, `finalize_decision`). The API already runs on the store with `SAAKSHYA_SERVICES=store` and is tested there
(T-API-90..113), but a case reaches review only through a TEST ONLY helper until the real worker and agents land in Week 2.

## 1. Completed
- Environment: both images build; `make doctor` matches the team lock hash (section 11).
- CCR-004 (API, UI, scoring contracts) decided by Nikhil and all in contracts 1.0.0; addendum A1-A9 accepted.
- Design notes: API, web, scorecard, Credit-Risk (incl. the fact-building table).
- Spikes R1-R4, R4 extension and two R4 reruns on the synthetic scenarios (section 4).
- SETUP guide validated on a fresh clone (1 Dec) and by a teammate (Saket, fixes in PR #62); final demo script (4 Dec, every
  API step run); Week 1 slides v5 (8 slides, PDF).
- Contracts 1.0.0 adaptation: suite green with no change needed in my paths; adapter and stub re-checked; OpenAPI snapshot and
  web types rebuilt on purpose (no diff).
- Review notes R-1 to R-4 acted on.

## 2. Implemented (code actually working)
| Part | Works on | Evidence |
|---|---|---|
| API: 13 endpoints (14 operations; `/cases` has GET and POST), error envelope, middleware, idempotency, bcrypt login, lockout, token revocation, decision bound to case version, run, proposal and CAM hashes | the real store (`LifecycleServices`) and the DEV ONLY stand-in | `src/saakshya/api/`; `tests/api` 159 passed; demo run 4 Dec (DEMO_SCRIPT) |
| React shell: login, protected routes, case list, case detail + review summary, synthetic banner, health footer, plain-text rendering of document text, OCR-confidence wording function | the API through the Vite proxy | `web/src/`; vitest 59 passed |
| Scorecard: strict YAML loader, validation, hash, engine, thin-file card, knock-outs, INCONCLUSIVE, synthetic `scorecard_v1.yaml` | pure kernel, no float | `src/saakshya/kernel/scoring/`; `tests/scoring` 147 passed |
| `ScoreResult` -> `RiskAssessment` adapter (CCR-004 item 1) | contracts 1.0.0 | `kernel/scoring/adapter.py`; T-SCR-90..99 |
| Identity checks (PAN, GSTIN structure, Udyam, name matching) and the fact table | pure functions; not called by the agent yet | `agents/credit_risk/{identity,facts}.py` |
| Credit-Risk agent | STUB: contract-valid empty output, nothing fabricated | `agents/credit_risk/agent.py`, T-CR-01..07 |
Not real yet: the decision screen, the evidence viewer, uploads, the real Credit-Risk agent.

## 3. Tests (Fri 4 Dec, inside the containers)
| Suite | Written | Executed | Passed | Failed | Skipped | Coverage (branch) |
|---|---|---|---|---|---|---|
| `tests/api` | 159 | 159 | 159 | 0 | 0 | `saakshya.api` 95 % |
| `tests/scoring` | 147 | 147 | 147 | 0 | 0 | `saakshya.kernel.scoring` 92 % |
| `tests/credit_risk` | 109 | 109 | 109 | 0 | 0 | `saakshya.agents.credit_risk` 98 % |
| web vitest (9 files, T-UI-01..15) | 59 | 59 | 59 | 0 | 0 | not measured |
| `make check` (whole repo, this branch) | 2168 | 2168 | 2164 | 0 | 0 | 4 xfailed: expected, in the finance group, not mine |
- On the fresh branch before my changes (= `integration` `36a09a3`): `make check` 2162 passed, 4 xfailed; contract snapshot
  tests (`-m contract_snapshot`) 62 passed. My batch adds T-SCR-99 and T-CR-07.
- Also green in every `make check`: ruff, ruff format, mypy (`Success: no issues found in 167 source files`), import-linter
  (`Contracts: 5 kept, 0 broken.`); web `tsc` typecheck clean.

## 4. Spike results
- R1 auth: bcrypt cost 13, passwords over 72 bytes refused cleanly, a dummy hash check for unknown users, catch `jwt.PyJWTError`. [spike_verdicts.md](spike_verdicts.md)
- R2 dev loop: Vite proxy works with no polling on the WSL2 Linux file system; browser check done in headless Chrome 158 (1 Dec). [spike_verdicts.md](spike_verdicts.md)
- R3 OpenAPI to TypeScript: types from the snapshot work; a schema change breaks `typecheck` as intended. [spike_verdicts.md](spike_verdicts.md)
- R4 scorecard sanity: 12 profiles spread A 1, B 2, C 3, D 2, E 4, 11 of 12 as expected; surprise P12 (70 % data is exactly the threshold); extension surprise P14 (inflated credits keep A unless Fraud raises GST_BANK_MISMATCH). [spike_verdicts.md](spike_verdicts.md)
- R4 reruns on Nikhil's scenarios (3 Dec, 4 Dec after PR #47): strict runs INCONCLUSIVE (no fraud detector yet); with stand-in fraud counts A = A (92 points), C = A, B INCONCLUSIVE; no grade moved after PR #47; bands not tuned. [spike_verdicts.md](spike_verdicts.md)

## 5. Contract changes requested (and Nikhil's decisions)
- CCR-004 (`docs/contracts/requests/CCR-004-api-scoring.md`), decided in `docs/contracts/decisions/CCR-003-004-decisions.md`
  section B: items 1 (RiskAssessment types), 2 (BOOL unit), 3 (Credit-Risk finding codes; `KYC_IDENTITY_MISMATCH` is a HARD
  blocker), 5 (error catalogue), 7 (config keys, CODEOWNERS), 9 (`UntrustedText`) and 11 ACCEPTED; 4 (review packet, new
  `ReviewPacket` type) and 6 (audit) ACCEPTED with changes; 8 (interfaces) ANSWERED.
- CCR-004 addendum A1-A9: A1-A5 in contracts 0.2.3; A6-A9 ACCEPTED (`CCR-003-004-supplement.md`).
- Request 5a (applicant name on `CaseRecord`) and #8 (username-taken code `E-API-009`): landed in contracts 0.2.5 (CCR-005).
- Nothing requested after the freeze; contracts 1.0.0 needed no change for my paths.

## 6. Edge cases addressed (examples; full tables in the design notes)
Unknown user and wrong password look identical; passwords over 72 bytes; forged, expired and `alg:none` tokens; disabled or demoted
users with old tokens; stale approvals (all four binding values); double submit and idempotency conflicts; HARD objection answers
refused; approval after an answered objection needs a reason; second `start_run` on a queued case (E-API-008, store guard);
oversized and streamed bodies; validation errors that do not echo input; hidden `<script>` text and applicant names rendered as
text; YAML floats, duplicate keys, gaps and overlaps; missing data never imputed (INCONCLUSIVE); thin file never better than B;
strict-int `scored_weight_pct`; no float anywhere in the scorecard core (T-SCR-99); the stub imports no LLM, store, ingestion,
orchestrator or API module (T-CR-07); OCR wording never says "below threshold" (CCR-001 Addendum D.2); Unicode look-alike
identifiers; same-initials and legal-form false friends.

## 7. Remaining work and Week 2 estimate
Week 1: nothing open in my scope except the owners' slide corrections (due 19:00 today) and Nikhil's review of this batch.
Week 2 (estimate, not a commitment): real Credit-Risk agent on the fact table, identity checks, scorecard and adapter (2 days);
decision screen (2 days); evidence viewer on Hansika's endpoint (1 day); upload screen using the OCR wording (1 day); remove the
adapter fallbacks as requests 5b, 5e, 5f and 5g land (half a day).

## 8. Risks and blockers
- No blocker.
- RISK: real grades need fraud findings: until the Fraud agent and detectors exist, a real run is INCONCLUSIVE (R4 rerun).
- RISK: no test yet covers a case the real worker completed; the store tests use a TEST ONLY helper for the worker.
- RISK: lockout during a live demo (R-1); recovery written in DEMO_SCRIPT (restart the API, about 10 seconds).
- RISK: the demo shows DEV ONLY data; presenters must say so (DEMO_SCRIPT rule).

## 9. Integration status
Compatible with contracts **1.0.0** (tag `contracts-v1.0`, `36a09a3`): the whole suite passes on it, the OpenAPI snapshot and
`web/src/api/schema.d.ts` rebuilt from it are byte-identical, the adapter and the stub validate against it. Merged into
`integration`: PRs #4, #5, #8, #15, #16, #24, #29, #36, #53, #64. Lifecycle functions: in use through `LifecycleServices`.

## 10. Git status
- Remote branches: `feat/rishith-api-ui-risk`, `docs/rishith-blocking-docstring-0.2.4`, `feat/rishith-week1-resync`,
  `feat/rishith-week1-slides-and-checks` (all merged).
- This batch, `feat/rishith-freeze-adapters-and-report`, on `integration` `36a09a3`: **PR #69** (batch C, base `integration`,
  open): `f393da6` adapter checked against 1.0.0, `e1be974` stub checked and imports pinned, `ce86ffd` slides v5, `afb5a8f`
  final demo script and status, `33ab9c7` this report, then the owners' slide corrections.

## 11. `make doctor` output (Fri 4 Dec 2026, on this branch)
```
== Saakshya toolchain doctor ==
in dev container : True
python           : 3.12.16 (x86_64)
uv               : uv 0.11.32 (x86_64-unknown-linux-gnu)
tesseract        : tesseract 5.3.0
git branch       : feat/rishith-freeze-adapters-and-report
uv.lock sha256   : 1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e
  bcrypt                       5.0.0            ok
  fastapi                      0.165.0          ok
  httpx                        0.29.0           ok
  hypothesis                   6.170.26         ok
  import-linter                2.17             ok
  langgraph                    1.2.24           ok
  langgraph-checkpoint-sqlite  3.1.3            ok
  mypy                         2.4.1            ok
  networkx                     3.7              ok
  ollama                       0.6.3            ok
  pandas                       3.1.1            ok
  pdfplumber                   0.11.11          ok
  pillow                       13.0.0           ok
  pydantic                     2.14.4           ok
  pyjwt                        2.15.1           ok
  pypdf                        7.2.0            ok
  pypdfium2                    5.15.2           ok
  pytesseract                  0.3.13           ok
  pytest                       9.2.0            ok
  pytest-cov                   7.1.0            ok
  python-multipart             0.0.34           ok
  pyyaml                       6.0.4            ok
  reportlab                    5.1.2            ok
  ruff                         0.17.6           ok
  structlog                    26.1.0           ok
  types-PyYAML                 6.0.12.20261122  ok
  uvicorn                      0.55.0           ok
ALL PINNED PACKAGES MATCH
```

## 12. What I need from others
- Nikhil: review and merge of batch C by 22:00 today; requests 5b, 5e, 5f, 5g (and the answer on `case_version` when an
  objection is answered), #2 (one CODEOWNERS line), #3 (`config/app.yaml`), #6 (`.env.example`), #7 (scenario B documents)
  in `REQUESTS_TO_NIKHIL.md`; a decision on the older words containing "disburs" in other owners' files under `src/` and
  `web/src` (found by the batch B check, not changed by me).
- Sathwik: the fraud detectors (Week 2), so real runs get a grade; the severity of `GST_BANK_MISMATCH` (R4 P14).
- Hansika: the parsed bureau, KYC and Udyam fields with F-kind evidence ids, and the evidence endpoint for the viewer (Week 2).
- Saket: the "risk grade available" policy rule and grade-to-rate pricing keys for A to E, for the real agent (Week 2).
- Every owner: corrections to their own slide by 19:00 today.
