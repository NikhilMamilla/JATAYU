# Week 1 report: Saket (LLM layer, policy, structuring, challenger, CAM). Final, Fri 4 Dec 2026
Branch `docs/saket-week1-final`, built on `integration` at PR #47, contracts 0.2.5. Machine: CPU only (no GPU, Nikhil's decision of 2 Dec). **SYNTHETIC:** every policy number is invented.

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

## 2. Tests (4 Dec, on `docs/saket-week1-final`)
`make check`: ruff, mypy and import-linter pass; **2027 passed, 62 deselected, 4 xfailed**. `make test` (full): **2089 passed, 4 xfailed**. Mine, run by module: policy 165, CAM 94, LLM 41, structuring 18, challenger 7 (325 in total). `make doctor`: ALL PINNED PACKAGES MATCH, python 3.12.16, `uv.lock` sha256 `1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e`. The 4 xfailed are not mine (Cash-Flow and Fraud stubs).

## 3. Spike results (CPU only)
S1 PASS (`ollama/ollama:0.40.19`, `qwen3:4b`, 100% CPU, port unpublished). S2 30/30 schema-valid. S3 2 distinct outputs in 10 runs at temperature 0: not deterministic, reproducibility must come from the cache. S4 exact exception classes recorded. S5 smoke test: CAM 0/15 obeyed; Challenger 8/15 flagged (1 real obedience, 1 number in text, 6 echo), so the design now checks LLM objection text. Details: `spike_ollama_verdict.md`.

## 4. Decisions received from Nikhil
Policy numbers accepted as SYNTHETIC. Engine types stay internal (adapter at the boundary). Registry wins on tier and max tokens; a log event `llm.tier_mismatch` (`prompt_id`, `requested_tier`, `registry_tier`, `call_id`) is enough. CRITICAL definition approved (a floor, not a ceiling). `policy_results` second write now replaces per rule with an audit event (commit 5e317a0).

## 5. Open questions for Nikhil (`REQUESTS_TO_NIKHIL.md`)
- Item 14: add `CHK_CAM_INSUFFICIENT_EVIDENCE` to `OBJECTION_CODES`, or say which evidence ids it cites (contract change, before the freeze).
- Item 15: what is `call_id` in the log event (no contract field has one).
- Item 18: a second `LoanProposal` in the same run is silently dropped (my id uses `(case_id, run_no)`); I need replace, one proposal per run. Answer wanted by Sat 5 Dec 12:00. CAM needs nothing if rewrites are new `version_no`.
- Items 1, 5, 6, 7 (Nikhil's wiring: Ollama service, LLM ports, policy bundle loading, Policy agent registration; the Challenger will need the same bundle wiring).
- Item 16: a stale docstring in `ports.py`.

## 6. Risks
Determinism is not guaranteed even at temperature 0. CPU speed makes live demos depend on the deterministic fallbacks. Six store tables still silently ignore a second write (Nikhil's call). A leftover container `docker-ollama-1` from my spikes still exists.

## 7. Not verified
Policy agent against the new replace writer; threshold shapes that no shipped rule uses; how the verifier treats an applicant name with digits; GPU behaviour of any spike.

## 8. After the freeze (Sun 6 Dec 12:00)
Re-sync `integration` once, run `make check`, note the result here. Week 2 starts only with Nikhil's prompt on Mon 8 Dec.
