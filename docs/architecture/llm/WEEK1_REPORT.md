# Week 1 report: Saket (LLM layer, policy, structuring, challenger, CAM) , 2026-12-02 snapshot
Branch `feat/saket-llm-policy-cam` (matches `origin/feat/saket-llm-policy-cam` at start). Written mid-week: Sat/Sun items are marked.

## 1. Completed
CCR-002 and v0.1/v0.2.1 gap list; LLM design note with `LLMPort` draft and error table; `FakeLLM` and guide; policy engine, loader, validator, hash; synthetic policy YAML v1; CAM verifier core; design notes for Policy, Structuring, Challenger (CRITICAL proposal), CAM (claim catalogue); spike scripts S2/S3/S4; STATUS.md.

## 2. Implemented (code that runs)
`kernel/policy/*` (8 modules), `config/policy/lending_policy_v1.yaml` (14 rules: 9 HARD, 5 SOFT, pricing, structuring), `agents/cam_writer/{verifier,lexicon}.py`, `llm/{draft_types,fakes,keys,hardening}.py`. Agent stubs are markers only (`IS_STUB = True`, no `run`).

## 3. Tests (executed in the dev container via `make check`)
`269 passed` in the whole repo (3 pre-existing). Mine: policy 143, CAM 88, LLM 30, stub markers 4, run with hypothesis property tests. Coverage: `kernel/policy` about 96 to 100 percent per module; `verifier.py` and `lexicon.py` 100 percent line and branch; `llm/*` 100 percent. mypy strict clean on `kernel/policy`; ruff, format and import-linter (5 contracts kept) green. Failed: none at the end. Not run: any test touching Ollama (none exist).
Real defects found by the tests and fixed: (1) the repo's no-float CI test rejected my `float` guards, removed (redundant); (2) the verifier accepted the Roman numeral character U+2163 because NFKC turns it into letters, fixed by checking raw characters first.

## 4. Spike results
S1 BLOCKED (no NVIDIA adapter visible in WSL). S2 to S6 NOT RUN. See `spike_ollama_verdict.md`. Model table: 5 rows, mostly UNVERIFIED; no provisional pair picked.

## 5. Contract changes requested
CCR-002 (pending Nikhil). Needs his explicit approval: item 5 (LLM objections capped and never sole blocker; touches D8/D13), item 12 (CaseReader additions), CRITICAL definition (challenger note). Also `REQUESTS_TO_NIKHIL.md` (image pin, app.yaml values).

## 6. Edge cases addressed
Policy: duplicate keys, tags, anchors, aliases, floats, dates, NUL, non-UTF-8, oversize, rule-count limit, contradictory ranges, HARD on_unknown, bool/float/NaN facts, lower-case enum bypass, off-by-one paise. Verifier: full-width and Arabic digits, fractions, Roman numerals, zero-width characters, look-alike letters, number words, currency, percent, dates, braces, markup, decision words, resolver crash.
Aligned with Nikhil's decisions A2/A12/A18 after reading them on `origin/integration`: no tolerance restated in policy, DSCR rule on `DSCR_PROFORMA`, HARD "risk grade available" rule.

## 7. Remaining work / Week 2 estimate
Needs contracts merged: adapters, agent `run()` stubs, Policy agent. Week 2: Ollama client, prompt registry, structured output + re-ask, real Policy and Structuring, Challenger checklist, claim builder and CAM Writer. Estimate: large; the client and CAM Writer are the biggest. Cannot start the client against a real model until the GPU question is solved.

## 8. Risks and blockers
**B1: no GPU visible; the reference machine for the LLM may not be able to run it.** Needs Saket (Windows driver check) and Nikhil (fallback plan). Policy numbers are invented. Determinism on GPU unproven. Model licences unverified.

## 9. Integration status
Built against contracts **v0.2.1** by reading `origin/integration`; not merged into my branch (not authorised yet). Local DTOs mirror CCR-002 and will become a thin adapter.

## 10. Git status
Branch `feat/saket-llm-policy-cam`. Only owned paths changed. Nothing pushed (Saket pushes).

## 11. `make doctor`
`uv.lock sha256 : 1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e`, `git branch : feat/saket-llm-policy-cam`, all pinned packages match (Python 3.12.16, ollama 0.6.3, pydantic 2.14.4, pyyaml 6.0.4). Send the hash to Nikhil to compare.

## 12. Needed from others
Sathwik: confirm `DSCR_PROFORMA` via `DscrReq`, `BOUNCE_COUNT` 6-month window, `INFLOW_CONCENTRATION` metric. Rishith: grade readable for pricing and `RISK_GRADE_AVAILABLE`. Hansika: fields for `SECTOR_CODE`, `BUSINESS_AGE_MONTHS`, `BUREAU_SCORE`, `BUREAU_AGE_DAYS`. Nikhil: CCR-002 decision, image pin, app.yaml keys.

## Open questions for Saket (one message)
1. Does this laptop have an NVIDIA GPU? If yes, is the Windows NVIDIA driver installed (what does `nvidia-smi` print in Windows PowerShell)? If no, should Sathwik be the reference machine?
2. Do you accept the synthetic policy numbers in `config/policy/lending_policy_v1.yaml`?
3. Policy agent: stub until Week 2 (the default I took)?
