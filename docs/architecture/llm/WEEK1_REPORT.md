# Week 1 report: Saket (LLM layer, policy, structuring, challenger, CAM). FINAL, 2026-12-04
Written on `integration` at PR #47 (contracts 0.2.5); answers section 5 added on contracts 0.2.6. Machine: CPU only (no GPU, Nikhil's decision of 2 Dec). **SYNTHETIC:** every policy number is invented.

## 1. Status of every item
WORKING = implemented and tested. STUB = honest stub, does no work. PLANNED = designed, no code.

| Item | State |
|---|---|
| CCR-002 (LLM, policy, CAM contract gaps) | WORKING as a process: decided by Nikhil (D1..D12), in contracts 0.2.4 |
| LLM layer: `fakes.py` (on the contract types), `error_codes.py`, `keys.py` (cache key), `hardening.py`, `limits.py` (registry decides tier and max tokens) | WORKING |
| LLM layer: Ollama client, prompt registry loader, re-ask, replay mode | PLANNED (Week 2) |
| Policy kernel: loader, validator, evaluator, hash, `contract_adapter`, `KernelPolicyEngine` | WORKING |
| Policy file `config/policy/lending_policy_v1.yaml` (14 rules: 9 HARD, 5 SOFT; SYNTHETIC) | WORKING |
| Policy agent | PARTLY WORKING: pass 1 (11 PRE_STRUCTURING rules) via `make_run(bundle)`; default `run` and pass 2 (3 PROPOSAL rules) are STUB or PLANNED |
| Structuring agent | STUB (`AGENT_STUB`); proposal adapter WORKING; algorithm PLANNED (Week 2) |
| Challenger agent | STUB (`run` added 4 Dec); objection and message adapters WORKING; checklist and LLM critique PLANNED (Week 2) |
| CAM Writer agent | STUB; sentence and version adapters, verifier and lexicon WORKING; claim builder and writer PLANNED (Week 2) |
| Spikes on CPU: S1 to S5 with `qwen3:4b` | DONE (verdict file); S6, large tier, GPU determinism: moved to Week 3 on Sathwik's GPU |
| Design notes: LLM, policy, Structuring, Challenger (CRITICAL approved 3 Dec), CAM with claim catalogue | DONE |

## 2. Tests (freeze sync, 2026-12-04 12:36 UTC, `integration` at `0030146`, contracts 1.0.0)
`make check`: ruff, mypy (167 source files) and import-linter (5 kept, 0 broken) pass; **2162 passed, 4 xfailed** (nothing is deselected now: the `test-unit` marker filter in the Makefile no longer excludes `contract_snapshot`, so `make check` equals the full run). `make test` (full): **2162 passed, 4 xfailed**. Mine, run by module: policy 165, CAM 94, LLM 41, structuring 18, challenger 7 (325 in total, unchanged since the 4 Dec run before the freeze). `make doctor`: ALL PINNED PACKAGES MATCH, python 3.12.16, `uv.lock` sha256 `1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e`. The 4 xfailed are not mine (all four are `tests/cash_flow/test_a6_a9_one_metric_per_run.py`: Cash-Flow and Fraud stubs).

## 3. Spike results (CPU only)
S1 PASS (`ollama/ollama:0.40.19`, `qwen3:4b`, 100% CPU, port unpublished). S2 30/30 schema-valid. S3 2 distinct outputs in 10 runs at temperature 0: not deterministic, reproducibility must come from the cache. S4 exact exception classes recorded. S5 smoke test: CAM 0/15 obeyed; Challenger 8/15 flagged (1 real obedience, 1 number in text, 6 echo), so the design now checks LLM objection text. Details: `spike_ollama_verdict.md`.

## 4. Decisions received from Nikhil
Policy numbers accepted as SYNTHETIC. Engine types stay internal (adapter at the boundary). Registry wins on tier and max tokens; a log event `llm.tier_mismatch` (`prompt_id`, `requested_tier`, `registry_tier`, `call_id`) is enough. CRITICAL definition approved (a floor, not a ceiling). `policy_results` second write now replaces per rule with an audit event (commit 5e317a0).

## 5. Questions for Nikhil: answered 4 Dec 2026 (`REQUESTS_TO_NIKHIL.md`)
- Item 14 ANSWERED: `CHK_CAM_INSUFFICIENT_EVIDENCE` is added to `OBJECTION_CODES` in contracts 0.2.6, so that objection needs no `ev_ids`. The other three post-CAM checks have no code; I tell Nikhil if one needs one.
- Item 15 ANSWERED: `call_id` is made by the Week 2 LLM client and appears only in the log event. No contract change.
- Item 16 ANSWERED: stale `CaseReader` docstring fixed in 0.2.6.
- Item 18 ANSWERED: one proposal per `(case_id, run_no)`, a rewrite replaces it and writes `AuditAction.RECORD_REPLACED` (0.2.6). A CAM rewrite is a new `version_no` (max existing plus 1); the highest is current; the same `version_no` with a different `cam_hash` raises, the same hash is a no-op.
- Item 20 (decided, Week 2 notes): metrics, risk assessments, proposals and findings replace (with a RECORD_REPLACED audit event; findings changed from keep-first on 4 Dec, DECISIONS_LOG entries 41 and 42); objections keep the first row and raise if material fields differ (severity, blocker class, origin, status, phase), so the Challenger must build the same id and fields for the same objection in round 2.
- Saket's Week 1 docs are consistent with contracts 0.2.6 after this PR. History (written before the freeze): his only remaining step was the post-freeze re-sync, planned for after Sun 6 Dec 12:00. It was done early, on Fri 4 Dec 2026; the result is in section 9.
- Still Nikhil's, open on 4 Dec: items 1, 5, 6, 7 (Ollama service, LLM ports, policy bundle loading, Policy agent registration; the Challenger needs the same bundle wiring).
  Updated 9 Dec 2026 (R-NK-03): items 6 and 7 are DONE. The orchestrator loads the policy bundle once and registers the real Policy agent (W2-NK-03, #81) and, since #164, the real Challenger, both through `make_run(bundle)`. Items 1 and 5 (the CPU `ollama` compose service, and the budgeted LLM ports with cache and call log) are NOT done: W2-NK-07 was reassigned to Saket as W3-SK-04 (Week 3), and `docker/docker-compose.yml` has no `ollama` service yet.

## 6. Risks
Determinism is not guaranteed even at temperature 0. CPU speed makes live demos depend on the deterministic fallbacks. The six store tables that silently ignored a second write (metrics, risk assessments, proposals, CAM versions, objections, findings) now replace or fail closed (contracts 0.2.6, PR #50). A leftover container `docker-ollama-1` from my spikes still exists.

## 7. Not verified
Policy agent against the new replace writer; threshold shapes that no shipped rule uses; how the verifier treats an applicant name with digits; GPU behaviour of any spike.

## 8. After the freeze (planned for Sun 6 Dec 12:00; done early on Fri 4 Dec)
History (the plan): re-sync `integration` once, run `make check`, note the result here. Week 2 starts only with Nikhil's prompt on Mon 7 Dec. Done early: Nikhil froze the contracts on Fri 4 Dec (tag `contracts-v1.0`); the result is in section 9.

## 9. Freeze sync result (2026-12-04, 12:36 UTC)
- Verified by me: `git tag -l contracts-v1.0` prints `contracts-v1.0` (commit `36a09a3`); `CONTRACT_VERSION = "1.0.0"` on `origin/integration` (`src/saakshya/contracts/__init__.py:176`); `integration` at `0030146`.
- Branch `docs/saket-week1-freeze-sync` created from that fresh `origin/integration`; docs only. `make doctor`: hash starts `1c059808`, ends `8975e`, ALL PINNED PACKAGES MATCH.
- Tests: `make check` and `make test` both 2162 passed, 4 xfailed; my modules policy 165, CAM 94, LLM 41, structuring 18, challenger 7. No failure, nothing in my paths needed a change after the freeze.
- Not verified: the Policy agent against the final replace writer (Week 2 test); GPU behaviour of any spike.
