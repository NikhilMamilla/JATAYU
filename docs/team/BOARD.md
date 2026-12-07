# SAAKSHYA WEEK 2 BOARD (Mon 7 Dec to Fri 11 Dec 2026)

Owner: Nikhil. Single source of truth for who does what this week. Read with `docs/team/MASTER_PROMPT.md` (v1.1).
Status of this file: COMPLETE DRAFT. All sections written; Nikhil confirms by Mon 7 Dec 12:00.
Last updated: Sun 6 Dec 2026, 21:40 IST (all sections written; section 8 decided; BOARD ready for Nikhil's read).

## 1. HOW TO USE THIS BOARD
- Your Claude Code reads your rows, does the next open task, and updates the Status column in its own PR (and in your status file `docs/team/status/<name>.md`; section 9 links to it).
- Never edit another person's rows. To change someone else's task, add a row to the Requests table (section 7).
- A task is DONE only when the "Done when" test passes and the real output is pasted in your status block (MASTER_PROMPT section 7).
- Times are IST. Defaults below can be changed by Nikhil in this header.

## 2. LEGEND
| Field | Values |
|---|---|
| Priority | **P0** demo path or Virtusa hard rule or safety invariant (never cut); **P1** other solution feature (done by Fri 25 Dec); **P2** polish (cut first) |
| Days | honest estimate in working days (a day is about 6 focused hours); capacity is 5 days per person this week, minus reviews and meetings |
| Status | `TODO`, `IN_PROGRESS`, `BLOCKED` (give reason and unblocker), `IN_REVIEW` (PR open), `DONE` (merged), `CUT` (moved or dropped, with reason) |
| ID | `W2-<owner>-<nn>`; owner codes NK Nikhil, HK Hansika, SW Sathwik, SK Saket, RS Rishith |
| Fallback | what to build against while the dependency is not merged (stub, fake, fixture, scripted test agent) |

## 3. THE WEEK AT A GLANCE
| When | What |
|---|---|
| Mon 7 Dec | Start-of-session checklist and acknowledgement (MASTER_PROMPT 6.1). `make doctor` and `make check` on every machine. Handover note from Saket due 12:00. Nikhil confirms this board by 12:00. |
| Tue 8 Dec | Upstream pieces first: SUPERSEDED step and policy-bundle wiring (Nikhil), detectors (Sathwik), parsers (Hansika). |
| **Wed 9 Dec 18:00** | **Mini-sync.** Open or merge PRs for work done so far. Nikhil merges what is green and runs `make check` on `integration`. Everyone syncs the same evening, swaps fakes for real pieces, reruns scenarios A, B, C. |
| Thu 10 Dec | Downstream work that consumes the upstream pieces (objection gate and loop, API wiring, Policy pass 2). |
| **Fri 11 Dec** | PRs open by 17:00 with evidence. Nikhil reviews 17:00 to 20:00. 20:00 freeze, `make doctor`, `make check`, scenarios A, B, C. Before 22:00: `integration` to `main` by merge commit, tag `week2-done`. |

**Re-baselined in section 8.3: gate G2a Fri 11 Dec and gate G2b Tue 15 Dec.** Original wording of the Week 2 gate (MASTER_PROMPT 15.4): real Cash-Flow metrics; real Fraud agent detects scenario B with transaction ev_ids on every cycle edge and reports `MULTIHOP_NOT_ASSESSABLE` for the single-account variant; real Policy agent wired with a loaded, hash-pinned bundle and APPROVE with no policy results blocked; Intake parses real PDFs for at least one bank layout; orchestrator objection gate with re-route loop, `SUPERSEDED` and a per-agent timeout; API on the real lifecycle; the four xfailed tests passing; scenarios A, B, C green end to end.

## 4. REVIEW TIERS (proposed; Nikhil may change)
Tier 1, Nikhil reviews and merges: contracts, store, approval invariant, policy limits and bundle, audit chain, orchestrator, CI, Docker, toolchain, auth and roles. Tier 2, one teammate reviews, Nikhil merges: everything else inside a member's own directories. Tier 3, docs and fixtures only: green `make check` is enough.

## 5. CROSS-TEAM DEPENDENCY MAP (who unblocks whom this week)
| Needs | From | Why | Fallback until it lands |
|---|---|---|---|
| Policy bundle wired in the worker (W2-NK-03) | Saket | register `make_run(bundle)`, run Policy pass 1 for real | Saket keeps testing the engine directly with the YAML |
| Real Fraud agent with REQUEST_RECHECK (Sathwik) | Nikhil | exercise the objection gate and re-route loop | scripted test agents that emit REQUEST_RECHECK and objections |
| Real Cash-Flow metrics (Sathwik) | Rishith, Saket | scorecard facts, policy facts | fact table with MISSING, dev services |
| Parsed documents and evidence endpoint (Hansika) | Rishith, Sathwik | evidence viewer, real input data | canonical fixtures from the generator |
| `ctx.ingest` wired to the real `IngestionService` (part of W2-NK-06) | Hansika | the real Intake agent can run through the graph | fake ingest port in her agent tests |
| Budgeted `LLMPort` and cache wiring (W2-NK-07) | Saket | Week 3 Challenger and CAM Writer | `FakeLLM` and `FakeLLMCache` |
| CCR-005 items 5b, 5e, 5f, 5g (W2-NK-09) | Rishith | remove adapter workarounds | existing adapter workarounds |

## 6. TASKS BY PERSON

<!-- SECTION:NIKHIL -->
### 6.1 NIKHIL (architecture lead; contracts, store, orchestrator, CI, synthetic ground truth, integration)
Capacity check (honest): P0 rows total about 6.25 days, P1 rows about 5.5, P2 about 0.5, against 5 days minus about 1 to 1.5 days of review, Wednesday sync and Friday freeze. **This does not fit. Cuts and handoffs are decided in section 8 once all five sections are written.** Order below is the order of work.

| ID | Task | Pri | Days | Depends on | Fallback | Done when (acceptance test) | Due | Status |
|---|---|---|---|---|---|---|---|---|
| W2-NK-01 | Team setup: commit `docs/team/MASTER_PROMPT.md` and this board; PR for `CODEOWNERS` (Structuring to Nikhil) plus a `DECISIONS_LOG.md` entry; ask Saket for the Structuring handover note; hand two P2 items to teammates (ADR 0004, ADR 0005, `layering.md` go to Rishith) | P0 | 0.25 | none | none | Files merged on `integration`; CODEOWNERS shows Nikhil for `agents/structuring/` and `tests/structuring/`; handover note received by Mon 12:00 | Mon 7 Dec | DONE for the files: #77 and #78 merged; D-R1 entry in #79 (open). CODEOWNERS parser lines wait for Tue 15 Dec. Saket's handover note received (PR #83) and checked; the open items are in DECISIONS_LOG 47. |
| W2-NK-02 | Objection `SUPERSEDED` step in the store; `StoreCaseReader.findings()` hides SUPERSEDED findings; a stale OPEN RULE objection from an earlier round no longer blocks approval | P0 | 1.0 | none | none | Tests: (a) a round-1 OPEN RULE objection marked SUPERSEDED in round 2 does not block APPROVE; (b) `findings()` returns no SUPERSEDED rows and a test pins that; (c) a withdrawn finding is replaced by a SUPERSEDED row with one audit event; (d) a CLEARED objection is never overwritten; `make check` green | Tue 8 Dec | IN REVIEW (#80) |
| W2-NK-03 | Policy bundle wiring at worker start: load `config/policy/*.yaml` once, refuse to start on an invalid bundle, put the real hash in place of `PROVISIONAL_POLICY_HASH`, set `ctx.policy`, register Saket's `make_run(bundle)`; `AgentInput.policy_hash` must equal the bundle hash or the agent fails with `POLICY_HASH_MISMATCH` (closes failure mode 5; Saket's requests 6 and 7) | P0 | 1.0 | Saket's loader and `make_run` (exist) | none | Tests: a bad policy file stops the worker with the policy error code; a bundle hash mismatch yields a FAILED Policy result and `AGENT_FAILED`; scenario A runs Policy pass 1 for real and writes 11 PRE results; `failure_modes.md` row 5 now has a test | Tue 8 Dec | IN REVIEW (#81) |
| W2-NK-03b | `load_scorecard()` at worker start, next to `load_active_bundle()`: refuse to start if the scorecard hash differs from `SCORECARD_V1_HASH`; Rishith registers his Credit Risk `make_run_from_text` using it (decision D-8: each owner registers their own agent) | P0 | 0.25 | W2-NK-03 | none | A worker whose scorecard hash differs from `SCORECARD_V1_HASH` refuses to start; the Credit Risk agent runs with the loaded scorecard on scenario A | Wed 9 Dec | TODO |
| W2-NK-04 | APPROVE with no policy results is blocked: a missing HARD result counts as UNKNOWN (`store/decisions.py`, about lines 174 to 190), with Saket | P0 | 0.5 | W2-NK-03 | none | Test: a run with zero policy results and a human APPROVE returns `E-DEC-006`; a run with all HARD PASS still approves | Wed 9 Dec | REASSIGNED to Saket (W2-SK-10); Nikhil reviews |
| W2-NK-05 | Objection gate and re-route loop in the orchestrator: Fraud REQUEST_RECHECK re-route (max `graph.max_reroutes_to_fraud`, 2) and Challenger round limit (`max_challenger_rounds`, 2); remaining blockers go to the human gate; document the checkpointer and `interrupt()` decision in the ADR (build only if time allows) | P0 | 2.0 | W2-NK-02; real Fraud agent (Sathwik) | scripted test agents that emit REQUEST_RECHECK and objections | Tests: a REQUEST_RECHECK causes exactly one Fraud rerun and stops after the limit; a replaced finding creates one `RECORD_REPLACED` audit event; a loop that never converges ends at the human gate with the open objection; kill -9 mid-loop recovers; scenario A, B, C still reach `AWAITING_APPROVAL`; the graph registers two Policy nodes (pre-structuring and post-structuring) with the stage passed in, not inferred from the store; the graph writes `inputs_ref["agent_statuses"]` (`"FRAUD=OK,CASH_FLOW=FAILED"`) for the Challenger; and writes `inputs_ref` `recheck_message_id` and `recheck_ev_ids` for Cash-Flow on a REQUEST_RECHECK | Thu 10 Dec | TODO |
| W2-NK-06 | Register real agents as they land (Cash-Flow, Fraud, Intake, Credit Risk, Policy) and run the integration test on scenarios A, B, C with real agents; fix the stub-status inconsistency (Credit Risk `ok` vs Intake and Challenger `inconclusive`) | P0 | 1.5 | the five real agents (each owner); fallback per agent | keep the agent's stub registered and say so in the run output | `tests/integration`: A reaches AWAITING_APPROVAL with real metrics; B is blocked with transaction ev_ids on the cycle edges; B single account shows `MULTIHOP_NOT_ASSESSABLE`; C flags the hidden instruction and the decision is unchanged; a forced agent failure never reaches the human gate; the four xfailed tests pass | Wed 9 Dec (first swaps), Fri 11 Dec (final) | TODO |
| W2-NK-07 | Budgeted `LLMPort` per agent plus cache and call-log wiring to the store (Saket's request 5); CPU-default `ollama` service in `docker-compose.yml`, image pinned by digest, port not published (Saket's request 1) | P1 | 1.5 | none | `FakeLLM` and `FakeLLMCache` | Test: an agent's `ctx.llm` enforces the call and token budget; a cache hit returns the identical stored result; `docker compose` starts the Ollama service on CPU and the port is not published | Fri 11 Dec | CUT: reassigned to Saket (W3-SK-04) |
| W2-NK-08 | Real per-agent timeout (entry 37, condition 3): design first (the shared SQLite connection may not cross threads), then wire `run_with_budget`; update the ADR | P1 | 1.5 | W2-NK-05 | keep the 15-minute heartbeat cap and say so | Test: a hung agent is stopped within its budget, becomes FAILED, case goes to `AGENT_FAILED`, never to the human gate; no connection shared across threads | design Thu 10 Dec; code may finish in Week 3 | CUT: moved to Week 4 (W3-NK-04, W4-NK-01) |
| W2-NK-09 | CCR-005 items 5b, 5e, 5f, 5g (store reads and guards Rishith asked for; each removes an adapter workaround in his API); read the exact text in `CCR-005-decisions.md` first | P1 | 1.0 | none | adapter workarounds stay | Each item has a store test; Rishith's workaround for it is deleted in his PR; no contract shape change without a CCR | Thu 10 Dec | CUT: moved to Week 3 (W3-NK-02) |
| W2-NK-10 | Generator realism: name variants and realistic bank narrations (Sathwik's request, so F3 and F4 are exercised); scenario B gets the same non-bank documents as A (Rishith's request 7); regenerate labels; never touch hold-out seeds 1000 to 1019 | P1 | 1.5 | none | Sathwik tests with his own fixtures | `tests/synthetic` green; labels updated and reviewed; scenario B grades from 100% of scorecard data; F3 EXACT now matches the planted same-party variants in the generator output | Thu 10 Dec | CUT: moved to Week 3, reduced (W3-NK-03) |
| W2-NK-11 | Hygiene: `.gitignore` adds `*.safetensors`, `*.onnx`, `*.pt`, `*.pfx`; make the objection-code count 13 in `DECISIONS_LOG.md` entry 43 and docs; answer Hansika's Week-2 order (agree Monday); check Sathwik's request 1 (config keys `recon` and `cashflow` landed); ask owners to fix their stale Week-1 doc lines (section 7) | P2 | 0.5 | none | none | PR merged; `git check-ignore` confirms the four patterns; entry 43 says 13 | Fri 11 Dec | PARTIAL: `.gitignore` already had the four patterns; entry 43 says 13 (#78). Hansika's order, Sathwik's request 1 check and the stale-doc-line asks are still open. |
| W2-NK-12 | Worker entry point: a process that claims jobs from the durable queue, calls `load_active_bundle()` at start-up (refuse to start on an invalid bundle), runs `start_and_run`, and runs the sweeper | P0 | 1.0 | W2-NK-03 | none | A started worker picks up an API-enqueued job, runs A/B/C to the human gate, and refuses to start on an invalid policy file; kill -9 mid-run is recovered by the sweeper | Tue 15 Dec | TODO |

**Recurring duties (not tasks, but they take time):** review Tier 1 PRs the same day; answer CCRs and requests within one working day; Wed 18:00 mini-sync; Fri freeze and promotion to `main`.

**Parked for Week 3 (Nikhil):** W3-NK-01 Structuring agent (design and stub from Saket; handover note due Mon 7 Dec 12:00; fallback owner Sathwik; deterministic, about 3 to 4 days); chaos suite (kill -9 at each node); red-team corpus review.

**Decisions waiting for Nikhil (do not block the week, but decide soon):** commit `b72a858` in public history (accept or make private); GitHub handles for CODEOWNERS if any still missing; what is judged on 31 Dec beyond the live demo; demo machine and model (only GPU is Sathwik's, about 4 GiB VRAM); hardware of Nikhil, Hansika and Rishith.

<!-- SECTION:SATHWIK -->
### 6.2 SATHWIK (finance and recon kernels, Cash-Flow and Fraud agents, benchmark; the only GPU laptop)
Starting point (Week 1, verified in his report): exact money maths, `FormulaPort`, cash-flow calculators (classification, flows, cash share, bounces, ABB, de-duplication, periods), benchmark scorer, 410 tests in his areas (406 pass, 4 expected failures), 100% coverage on his modules, 76-value dry run with 0 mismatches, cycle-search and name-matching spikes, GPU spikes S1 to S6. **No fraud detector exists. Both agents are honest stubs.**
Capacity check (honest): P0 rows total about 5.75 days and P1 rows about 3.0 against 5 days. His own Week-2 estimate was 7.5 to 8. **The P1 rows move to Week 3 unless P0 finishes early; the exact cut line is set in section 8.** Week 3 is reserved for the model benchmark on his GPU with Saket.
Rules for this section: numbers only from `kernel/`; every Fraud finding cites transaction `ev_ids` (kind `T`); thresholds tuned on development seeds 1 to 20 only, never the hold-out seeds 1000 to 1019; the label author is Nikhil, so never edit labels.

| ID | Task | Pri | Days | Depends on | Fallback | Done when (acceptance test) | Due | Status |
|---|---|---|---|---|---|---|---|---|
| W2-SW-01 | Start-of-session checklist and acknowledgement; confirm his request 1 (config keys `recon` and `cashflow`, `recon.tolerance_bp: 1000`) landed in `config/app.yaml`; confirm with Nikhil the open design questions in R-SW-01 | P0 | 0.25 | none | none | `make doctor` ends with ALL PINNED PACKAGES MATCH; `make check` baseline pasted; acknowledgement posted; R-SW-01 answered | Mon 7 Dec | IN_REVIEW (doctor and check green Sun 6 Dec; config keys confirmed in `config/app.yaml`; R-SW-01 answered in 7.1; new R-SW-03, R-SW-04) |
| W2-SW-02 | Remaining Cash-Flow calculators in `kernel/finance`: `EMI_OUTFLOW` detection, `TOTAL_INFLOW_ADJ` (turnover minus excluded credits; unknown id or a debit gives INCONCLUSIVE with an error), `AVG_MONTHLY_TURNOVER`, `DSCR` from financial statements (INCONCLUSIVE without financials), `DSCR_BANK_PROXY` under its own code | P0 | 0.75 | none | none | Hand-calculated golden values and hypothesis property tests for each; zero `float` in `kernel/` (guard test passes); the 76-value dry-run script still shows 0 mismatches | Mon 7 Dec | IN_REVIEW (branch `feat/sathwik-cashflow-calculators`; make check 2207 passed, 4 xfailed; dry run 0 mismatches) |
| W2-SW-03 | Real Cash-Flow agent (`IS_STUB = False`): writes exactly one RANGE metric each for `ABB`, `BOUNCE_COUNT`, `CASH_DEPOSIT_SHARE`, `MONTHS_COVERED` plus one FY `DSCR` (decision A9); PARTIAL and INCONCLUSIVE handled; builds all metrics in memory first and writes none on a contract violation; handles `REQUEST_RECHECK`; remove the 4 `xfail` markers in `tests/cash_flow/test_a6_a9_one_metric_per_run.py` in the same PR (strict xfail fails CI once they pass) | P0 | 1.0 | W2-SW-02 | none | The 4 formerly xfailed tests pass; scenarios A, B, B-single, C produce the expected metrics through the real store; second write of the same batch creates zero `RECORD_REPLACED` events; the agent never imports store, llm or ingestion | Tue 8 Dec (PR for the Wed sync) | IN_REVIEW (branch `feat/sathwik-cashflow-agent`; A, B, B-single, C reach AWAITING_APPROVAL with real metrics; replay 0 `RECORD_REPLACED`; the four T-A69-01 still xfail, each only on Fraud's `BANK_TO_GST_RATIO`, so the markers stay until W2-SW-04 (R-SW-03); `TOTAL_INFLOW_ADJ` on re-check waits for R-SW-04) |
| W2-SW-04 | `kernel/recon` core: period alignment (never pro-rate; `NO_ALIGNED_WINDOW`), GST vs bank reconciliation with direction (`BANK_ABOVE_GST` / below), `diff_bp` with larger-side denominator, `MISSING_FILING`, `UNIT_ANOMALY` (suppresses the mismatch), exactly one RANGE `BANK_TO_GST_RATIO` (decision A6), severity table (up to 2x tolerance MEDIUM, beyond HIGH, +1 with a round-trip on the same credits) | P0 | 1.0 | Nikhil's scenario B non-bank documents (W2-NK-10) for B | canonical fixtures for A and a hand-built GST fixture for B | Worked examples from the design note pass: 847 bp WITHIN, 1949 bp MEDIUM, exactly 1000 bp WITHIN and one paisa more OUTSIDE; a 1.35x bank-to-GST case gives 2593 bp which is **HIGH** (this answers Rishith's P14 question: the mismatch caps the grade at D); unit-anomaly case produces `UNIT_ANOMALY` and no mismatch; if Nikhil agrees R-SW-03, the Fraud agent (still `IS_STUB = True`) writes the one RANGE ratio, last in its batch, on every completed run in any status (recon note, ratio invariant), and the four T-A69-01 markers come off in this PR | Wed 9 Dec | TODO |
| W2-SW-05 | Party matching v2 (EXACT merges, POSSIBLE only reports with severity cap MEDIUM) and the round-tripping detector (debit and credit with the same party within 30 days, amounts within 10%, greedy date order; at least 2 pairs or at least 5% of turnover; MEDIUM, HIGH at 5 pairs or 15%); emits `REQUEST_RECHECK` with the suspicious credit ev_ids | P0 | 0.75 | W2-SW-04 | EXACT-only matching (POSSIBLE added in Week 3) | Detects the planted round-trip; the benign look-alikes (regular monthly supplier, month-end salary spike, refund and its reversal) are not flagged; every finding cites transaction `T` ev_ids | Thu 10 Dec | TODO |
| W2-SW-06 | Bounded cycle search in `kernel/recon` (own DFS, length 2 to 5, 6 on deep check, budgets counted in steps: 2,000,000 edge steps, 10,000 cycles, graph limits 5,000 nodes and 50,000 edges, strongly-connected-component pre-filter, validity rules V1 to V5); `MULTIHOP_NOT_ASSESSABLE` when only one statement exists; `CYCLE_SEARCH_TRUNCATED` is never read as clean | P0 | 1.0 | Nikhil's scenario B related-party statements (exist) | none | Scenario B: the A to B to C to A cycle of Rs 50,000 per leg within 40 days is found with the exact transaction ids on every edge; `B_circular_single_account` gives `MULTIHOP_NOT_ASSESSABLE`, never "clean"; result identical regardless of insertion order; budget hit emits `CYCLE_SEARCH_TRUNCATED`; matches the brute-force oracle on 200 random graphs | Thu 10 Dec | TODO |
| W2-SW-07 | Real Fraud agent (`IS_STUB = False`): runs reconciliation, round-tripping and cycle search; writes findings with transaction ev_ids; sends `REQUEST_RECHECK` only when its exclusion set strictly grows (max 2 re-routes); re-run writes the same finding id; writes the `SUPERSEDED` version of a withdrawn finding (needs Nikhil's W2-NK-02); integrity summary cites Intake's `HIDDEN_TEXT`, `TAMPER_METADATA`, `BALANCE_BREAK` findings and never re-detects | P0 | 1.0 | W2-SW-03 to 06; W2-NK-02 for SUPERSEDED; Hansika's Intake findings for the integrity summary | fixtures with scan signals for the integrity summary; replace-only test if NK-02 is not merged | Scenario B is BLOCKED with transaction ev_ids on every cycle edge; the re-check loop terminates; a second identical run produces zero audit events; the agent never calls an LLM; failure of the agent produces `AGENT_FAILED`, not a silent pass; the RANGE `BANK_TO_GST_RATIO` invariant holds (recon note, ratio invariant: one per completed run in any status, written last; a failed run or a writer failing after N records leaves none; tested on A, B, B-single, C, no GST, GST side 0, unit anomaly, a re-check round) | Fri 11 Dec (may spill to Mon 14 Dec if W2-SW-04 or 06 slips; tell Nikhil by Wed) | TODO |
| W2-SW-08 | Remaining detectors: window dressing (at least 40% of a month's credits in the last 3 days and at least half paid out to the same parties in the first 5 days of the next month), related party (INFO below 25% share), reversal pattern (at least 3 reversed credits, at least 5% of credits, at least half near month or quarter end) | P1 | 1.0 | W2-SW-05 | none | Each has a positive case and the benign look-alikes untouched; severities as in the design note; transaction ev_ids on every finding | Week 3 unless early | CUT: moved to Week 3 (section 8) |
| W2-SW-09 | ITR vs GST and financial statements vs GST reconciliation (`ITR_TO_GST_RATIO`, `FS_TO_GST_RATIO`) with the legitimate-gap reasons from the design note | P1 | 0.5 | W2-SW-04; Hansika's ITR and financials parsers (Week 3) | canonical fixtures | Worked examples pass; INCONCLUSIVE where a window does not align | Week 3 | CUT: conditional bundle (8.7) |
| W2-SW-10 | `INFLOW_CONCENTRATION` metric (Saket's soft rule POL-CON-001 is UNKNOWN until it exists) and `MONTH_END_SPIKE_RATIO` | P1 | 0.5 | W2-SW-02 | rule stays UNKNOWN and follows its WARN | Golden values; metric id deterministic; POL-CON-001 evaluates PASS or FAIL on scenario A | Week 3 | CUT: moved to Week 3 (section 8) |
| W2-SW-11 | Tuning on development seeds 1 to 20 only, then a benchmark run on A, B, C with `benchmarks/accuracy/scoring.py`: report recall, precision and **every miss and near-miss**; run the 5-run consistency check on the same case; never touch the hold-out seeds | P1 | 1.0 | W2-SW-07 | scenario labels as they are | A written report with the exact command, seeds and date; misses listed even if the rates look good; numbers labelled "measured on development seeds", targets stay "proposed" | Week 3 (final accuracy run is Week 4, Nikhil runs the hold-out) | CUT: moved to Week 3 (section 8) |
| W2-SW-12 | One backward-compatible generator batch (relayed from Nikhil, 6 Dec): bureau report kind with `history_months`; F evidence ids for the application's name, PAN, GSTIN and commencement date; a Udyam number in the portal format; a real GSTIN state code (the generator writes `00`); the missing F evidence id for `current_maturities_ltd_paise` (R-SW-05) | P1 | 1.0 | W2-SW-04 PR open; R-SW-06 (answered) | none | The 76-value dry run still shows 0 mismatches; no existing golden value changes (tests/synthetic, scenario labels, my T-CFA-02 values); scenario A's `DSCR` cites 4 of 4 inputs; hold-out seeds 1000 to 1019 never generated; GSTIN state code 36 with the check digit invalid on purpose; new generator tests: every generated GSTIN fails the real checksum (algorithm only inside the test) and its embedded PAN matches `[A-Z]{5}[0-9]{4}[A-Z]` with a valid holder-type letter; bureau `history_months` as the scorecard reads it (thin file under 6) unless R-HK-02 says otherwise; Tier 1 review by Nikhil | Fri 11 Dec (returns to Nikhil if Sathwik is more than 1 day behind at Wed 18:00) | TODO (starts after the W2-SW-04 PR is open; edit rights in `synthetic/generator/` for these five fields only, until the PR merges, R-SW-06) |

**Notes for Sathwik's Claude Code**
- Scenario B has no GST or ITR documents until Nikhil's W2-NK-10; do not weaken the reconciliation to cope, use the hand-built fixture.
- The 3 to 4 hostile-text cases from his GPU spike S5 are Saket's concern for the LLM; the Fraud agent uses no LLM.
- Realistic name variants and narrations are being added to the generator by Nikhil; until then, F3 and F4 results stay labelled "same-author, synthetic".
- Do not edit labels, the generator, or `kernel/policy`.

<!-- SECTION:HANSIKA -->
### 6.3 HANSIKA (ingestion and Intake agent; upload and evidence routers; PDF renderers)
Starting point (Week 1, verified in her guide): file validators with 100% line and branch coverage (164 tests: 159 ingestion + 5 intake), CCR-001 accepted into the frozen contracts, a 10-stage design with 73 written failure cases, spikes S1 to S4 with measured results (S5 tamper metadata deferred), an honest Intake stub. **Not built: parsers, OCR path, scanner, child-process runner, upload service, classifier, evidence builder.** The limits (120 s, 2 GiB, 128 MiB per decoded stream, 200,000 objects) are written down but **not enforced and not proven on the dev image** (her risk R6).
**Capacity check (honest, and the most serious on the board):** her own estimate for the full ingestion pipeline is about 18 working days, plus roughly 2 days for PDF renderers (they are needed to test any parser, and are on her list in the architecture). Weeks 2, 3 and 4 give 15 working days, and Rishith's evidence viewer and the red-team document corpus also depend on her. **It does not fit even over three weeks.** Week 2 below is therefore the smallest slice that gives the team real parsed bank data, and the backlog table after it is ordered by what the demo needs. Hard scope decisions (which parsers, which layouts, what moves to a teammate) are made in section 8 with Nikhil.
What Week 2 deliberately does not need: the rest of the team builds against Nikhil's canonical fixtures (decision D3), so nobody is blocked while real PDF ingestion matures.

| ID | Task | Pri | Days | Depends on | Fallback | Done when (acceptance test) | Due | Status |
|---|---|---|---|---|---|---|---|---|
| W2-HK-01 | Start-of-session checklist and acknowledgement; agree the Week-2 order with Nikhil (this board is the proposal); `make doctor` and `make check` baseline pasted | P0 | 0.25 | none | none | Acknowledgement posted with an honest estimate against 5 days; Nikhil confirms the order or cuts | Mon 7 Dec | TODO |
| W2-HK-02 | Child-process runner (R-ING-01, a MUST): `spawn` start method, `setrlimit(RLIMIT_AS)` of 2 GiB set before any PDF library is imported, 120 s timeout enforced by the parent, parent re-validates everything the child returns against the contracts; the child never touches the database, stored files or network; **prove the limits actually bind on the dev image** (her risk R6) | P0 | 1.0 | none | none | Tests with synthetic hostile inputs: a decompression-bomb PDF gives `E-ING-002` or `E-ING-005`; an infinite-loop fixture is killed at the (test-shortened) timeout with `E-ING-001`; a crashing child gives `E-ING-003`; output that fails re-validation gives `E-ING-003`; the parent never imports a PDF library; no document content, name or amount appears in any log line; command output pasted showing the memory cap really bit inside the dev container | Tue 8 Dec | TODO |
| W2-HK-03 | Minimal PDF renderer for **one** bank layout from Nikhil's canonical fixtures (reuse the S4 spike's renderer; `reportlab` only), with three variants: clean, one tampered or deleted row, and a hidden-text variant for scenario C. A second layout is P2 | P0 | 0.75 | Nikhil's fixtures (exist); name variants and narrations from W2-NK-10 when they land | the S4 spike PDFs as they are | The rendered PDF of scenarios A, B and C passes `check_pdf_bytes`; text can be extracted back; the tampered variant fails the running-balance check in W2-HK-04; renderer output is byte-identical for the same fixture and seed | Tue 8 Dec | TODO |
| W2-HK-04 | Core of the bank-statement path: extraction wrapper (pdfplumber for words and table rows, pypdfium2 for page objects; close each page after use; silence every parser logger), normalisation (integer paise, Indian digit grouping, `(1,234.00)` negative, Dr/Cr, dates, unit recorded as written and never rescaled, ambiguous values rejected with `E-ING-008`), running-balance validation (`BALANCE_BREAK` with ROW, OPENING or CLOSING; never corrects a number) | P0 | 1.5 | W2-HK-02, W2-HK-03 | operate on fixtures and spike PDFs until W2-HK-03 is merged | Property tests for amounts and dates; every row of the clean rendered PDF equals the fixture row; every tampered or deleted row in the tampered variant is detected (8 of 8, as in S4); `1.234,56` and dd/mm versus mm/dd ambiguity are refused; hypothesis fuzzing of arbitrary bytes never raises | Wed 9 Dec | TODO |
| W2-HK-05 | Bank layout profile for the one rendered layout (header labels, date format, amount style, balance style, repeated header and footer patterns; no x coordinates) plus the generic fallback that is accepted only if the balance check passes for every row (else `E-ING-004`) | P0 | 1.5 | W2-HK-04 | none | The profile parses the clean and the shifted variants with zero silent row errors (S4 shifted layout by 25 points must still pass); the generic parser accepts no wrong row on the S4 corpus (2,751 rows) and refuses an ambiguous or tampered unprofiled statement; parse time stays within the 120 s budget; result is a `BankStatement` with the profile id (`GENERIC` for the fallback) | Thu 10 Dec | TODO |
| W2-HK-06 | Evidence builder and persistence through the ports (deterministic ids: `P` one per page at row 0; `T` page of the row start, 1-based ordinal; `R`, `F`, `S` 1-based ordinals; page 0 reserved for whole-document evidence), rows first and checkpoint last, idempotent replay; then the **real Intake agent** (`IS_STUB = False`, via `ctx.ingest` only): writes `DOC_MISSING`, `DOC_TYPE_UNCERTAIN`, `DOC_DUPLICATE`, `EXTRACTION_FAILED` and the balance finding; `ok` or `inconclusive`; never raises | P0 | 1.5 | W2-HK-05; `ctx.ingest` wired to `IngestionService` (R-HK-01, Nikhil) | a fake ingest port injected in the agent tests; keep the stub registered until the wiring lands | The same PDF ingested twice produces the same ids and zero extra rows or audit events; a worker killed after the rows and before the checkpoint re-parses and upserts with no change; a failed document does not stop the others and a missing required type gives `NEEDS_DOCS`; scenarios A, B, C walk the real Intake through the graph; the agent imports no store, llm or orchestrator module; a case with no applicant bank statement ends INCONCLUSIVE or blocked and never reaches `AWAITING_APPROVAL` | Fri 11 Dec for the evidence builder; **the Intake agent may finish Mon 14 Dec** (tell Nikhil by Wed if so) | TODO |

**Not in Week 2, but already scheduled (needed for Week 4 feature-complete on Fri 25 Dec).** Nothing here is dropped. The estimates are hers from the design note (about 18 days in total); the order below is by what the demo needs. Hard cuts and any move to a teammate are decided in section 8.
| ID | Task | Pri | Days | Target week | Reason for the order |
|---|---|---|---|---|---|
| W3-HK-01 | Hidden-text and tamper scanner (seven page-object rules, thresholds already in `config/app.yaml`; active content; injection phrases; run spike S5 first, until then metadata signals stay LOW); Intake writes `HIDDEN_TEXT`, `TAMPER_METADATA`, `ACTIVE_CONTENT`, `INJECTION_PHRASE` | P0 | 1.5 | Week 3, first | scenario C is a P0 demo case; Sathwik's Fraud integrity summary and the Challenger read these findings |
| W3-HK-02 | Upload service and router (chunk assembly, whole-file SHA-256, `E-UPL-001` to `E-UPL-010`, idempotent, password attempts counted to 3, `DOCUMENT_UNLOCK_FAILED` audit events); resumable upload in the browser stays P2 | P0 | 1.5 | Week 3 | the officer's first screen; Rishith's upload screen depends on it |
| W3-HK-03 | Classification by rules (strong, supporting and structural cues; accept at score 80 and a 20-point lead; officer slot disagreement always raises `DOC_TYPE_UNCERTAIN`); LLM tie-break is P2 | P0 | 1.0 | Week 3 | needed before the other parsers can be chosen |
| W3-HK-04 (REASSIGNED to Sathwik, W3-SW-01) | GST-3B parser (needed for the GST vs bank reconciliation), then financial statements (needed for DSCR) | P0 | 1.5 | Week 3 | feeds Sathwik's reconciliation and Cash-Flow |
| W3-HK-05 (REASSIGNED to Rishith, W3-RS-07) | KYC, Udyam, bureau and loan-application parsers (read from the document or `None`; subject from the officer slot; PAN and GSTIN structure only) | P0 | 2.0 | Week 3 to 4 | needed for the HARD policy facts `KYC_MATCH`, `UDYAM_VALID`, bureau score |
| W3-HK-06 | Evidence router (`api/routers/evidence.py`) for Rishith's evidence viewer | P1 | 0.75 | Week 3 | UI viewer; fallback is the dev view |
| W3-HK-07 (conditional, 8.7) | GST-1 and ITR parsers | P1 | 1.5 | Week 4 | ITR vs GST and GST-1 vs GST-3B checks (Sathwik W2-SW-09) |
| W4-HK-01 | OCR path (Tesseract, 300 dpi, line removal, deskew, 30 s per page, mandatory balance and date checks, `LOW_OCR_CONFIDENCE`) | P1 | 1.5 | Week 4 | demo uses text PDFs; OCR is robustness, but "nothing left out" so it stays |
| W4-HK-02 | Extra layouts (a second and third bank layout, a second GST layout) and the revised-return flag (needs a CCR) | P2 | 0.5 each | Week 4, only if time | the claim stays "synthetic layouts only" until then |

**Notes for Hansika's Claude Code**
- Never claim support for real bank formats; the claim is "synthetic layouts we render ourselves".
- Real account numbers stay forbidden (J2 gate): no hashing or storing of anything that looks real until the HMAC scheme exists.
- No document content, names, amounts, file names or passwords in any log line; every parser library logger goes on `SILENCED_LOGGERS`.
- Do not edit `contracts/`, the store, the generator or labels; need a contract change? write a CCR.
- Open question to settle with Rishith (R-HK-02): is counting printed bureau account rows acceptable extraction for `history_months` and the delinquency counts.

<!-- SECTION:SAKET -->
### 6.4 SAKET (LLM layer, Policy agent, Challenger, CAM Writer; Structuring moved to Nikhil)
Starting point (Week 1, verified in his guide): policy engine real and tested (14 synthetic rules, 9 HARD and 5 SOFT; 165 tests), Policy agent **pass 1 real** (11 PRE rules, scenario A), CAM sentence verifier V1 to V8 real (100% line and branch), `FakeLLM`, cache key, hardening and limits real, spikes S1 to S5 on CPU with `qwen3:4b`, CCR-002 accepted. **Not built:** the real Ollama client, the prompt registry loader, re-ask and replay, Policy pass 2, policy findings and the exceptions list, the Challenger, the CAM Writer (all three are stubs). Structuring is no longer his: Nikhil builds it in Week 3, and Saket only writes the handover note.
**Capacity check (my estimate; his files give none, so he must confirm or correct it in W2-SK-01):** P0 about 5.5 days, P1 about 1.75 days, P2 0.25 day, about 7.5 in total against 5. **Does not fit** (the cut is in section 8). The order below puts the deterministic work first (Policy pass 2, Challenger checklist, template-only CAM Writer) because it carries the demo and needs no model. The LLM parts (client, critique, rewording) come after it. The demo never depends on the model: every LLM path has a template or checklist fallback.
Key design facts to keep in mind (from his guide): LLM text never decides a number or a block; only RULE-origin objections block approval; a second write of the same objection must have the same id and the same material fields or the store raises; a CAM rewrite is a new `version_no`; a policy rewrite replaces per rule.

| ID | Task | Pri | Days | Depends on | Fallback | Done when (acceptance test) | Due | Status |
|---|---|---|---|---|---|---|---|---|
| W2-SK-01 | Start-of-session checklist and acknowledgement; **Structuring handover note** (inputs from Policy, binding-constraint rule, open questions; docs-only PR; R-NK-01); confirm or correct the estimate above; `make doctor` and `make check` baseline pasted | P0 | 0.25 | none | none | Handover note merged by Mon 12:00 IST; acknowledgement posted with an honest estimate against 5 days | Mon 7 Dec (note by 12:00) | TODO |
| W2-SK-02 | Policy agent pass 2 and findings: after Structuring only the 3 PROPOSAL rules (`POL-AMT-001`, `POL-TEN-001`, `POL-DSCR-001`) with `stage=PROPOSAL`; findings `POLICY_HARD_FAIL`, `POLICY_SOFT_FAIL`, `POLICY_UNKNOWN_FACT`, `NO_FEASIBLE_STRUCTURE`; exceptions list; test against the replace-on-write store (pass 2 never touches pass 1 rows; latest pass 2 wins); `IS_STUB = False` | P0 | 1.0 | Bundle on `ctx` (W2-NK-03, due Tue) | test against the engine directly with a bundle built in the test | HARD FAIL and HARD UNKNOWN both block; pass 2 twice with a changed proposal leaves one row per rule and a `POLICY_RESULTS_REPLACED` event; `POLICY_HASH_MISMATCH` returned when the input hash differs from the bundle; the agent never touches `ctx.llm`; scenarios A, B, C give the expected policy results | Tue 8 Dec (Wed if the bundle lands Tue evening) | IN_REVIEW (PR #84; IS_STUB stays True until Nikhil updates the marker test; bundle on ctx pending W2-NK-03) |
| W2-SK-03 | Challenger deterministic checklist, all 11 rows (`CHK_POLICY_HARD`, `CHK_CRITICAL_FINDING`, `CHK_AGENT_FAILED`, `CHK_AGENT_INCONCLUSIVE`, `CHK_GST_MISSING`, `CHK_FALLBACK_USED`, `CHK_MISSING_MONTHS`, `CHK_STALE_BUREAU`, `CHK_NEAR_LIMIT`, `CHK_CONTRADICTION`, `CHK_BINDING_NOT_REQUESTED`); deterministic objection ids and material fields (so round 2 re-raises identically); blocker class per design; CRITICAL is a floor | P0 | 1.5 | Bundle on `ctx` (for `CHK_NEAR_LIMIT`, `CHK_STALE_BUREAU`); proposal from fixtures (Structuring is Week 3) | fixture proposal; skip `CHK_BINDING_NOT_REQUESTED` until a real proposal exists | One test per `CHK_*` code: fires on its trigger, silent otherwise; the same objection raised in round 2 is a no-op in the store; a changed severity is refused with `ConflictingWriteError` (the test proves the ids are stable); `CHK_FALLBACK_USED` cites LLM call ids and `CHK_BINDING_NOT_REQUESTED` cites the proposal id | Wed 9 Dec | TODO |
| W2-SK-04 | Entry-43 test: for every `CHK_*` code the checklist emits non-empty `ev_ids` wherever `challenger_design.md` section 2 names evidence; list the codes that legitimately cite non-evidence ids | P0 | 0.25 | W2-SK-03 | none | One parametrised test over all 13 codes; failing case demonstrated by removing the evidence from a fixture | Wed 9 Dec | TODO |
| W2-SK-05 | CAM Writer, template-only path (real agent): claim builders for the 17 claim codes, evidence resolution (`CLAIM_MISSING_EVIDENCE` instead of a guess), placeholders filled by code, every sentence through the verifier, new `version_no` on rewrite, `insufficient_evidence` section and `CHK_CAM_INSUFFICIENT_EVIDENCE` when deleted over total candidate sentences is above 20%, `fallback_used` flag | P0 | 2.0 | Real metrics and findings (Sathwik W2-SW-03 to 07; fixtures until then); proposal from fixtures | build claims from the canonical fixture for scenarios A, B, C | A full CAM for scenarios A, B, C with **zero** model calls; no digit, number word or currency outside a placeholder in any sentence (verifier on every output); the same inputs give a byte-identical CAM; an unresolvable evidence id deletes the sentence and never reaches the officer; only `CLAIM_NO_FRAUD_SIGNALS` may say there are no fraud signals, and only when the checks ran | Thu 10 Dec and Fri 11 Dec (finishes Fri) | TODO |
| W2-SK-06 | End-to-end proof that the LLM cannot override a HARD rule (Nikhil's open item 10): through the real graph with a scripted `FakeLLM` that emits an approving objection, a cleared objection and a number-changing sentence, the case still cannot be approved, the HARD result stays, and the verifier deletes the sentence | P0 | 0.5 | W2-NK-05 (objection gate, Thu); W2-SK-02, 03, 05 | the same test at agent level now, graph level when the gate lands | Test passes through the real graph; test fails if the approval-blocking function is made to ignore RULE origin (mutation shown) | Fri 11 Dec | TODO |
| W2-SK-07 | Real Ollama client and prompt registry loader: the pipeline in his design (budget, render the versioned prompt, harden untrusted text, cache lookup, call with HTTP timeout, schema validation, single re-ask, fallback with `E-LLM-00x`, cache OK results only, record the call); check input length before calling (S4: an over-long prompt returns an empty string and raises nothing); the registry decides tier and `max_tokens`; failures return as values, never as exceptions | P1 | 1.5 | `OllamaPort` compose service (W2-NK-07) for a live run | tests against a local fake HTTP server; no model needed to merge | Errors 001 to 007 each produced and mapped by a test; a cache hit returns the identical answer; `FakeLLM` and the real client satisfy the same port contract tests; a live smoke run on his CPU laptop recorded honestly (speed and misses) | Fri 11 Dec (may spill to Week 3) | CUT: moved to Week 3 (section 8) |
| W2-SK-08 | Replay mode and re-ask: a recorded run replays with no model call and gives the same result (reproducibility comes from the cache, not the model: S3 gave 2 distinct outputs in 10) | P1 | 0.25 | W2-SK-07 | none | A run recorded once and replayed gives identical CAM and objections | Fri 11 Dec or Mon 14 Dec | CUT: moved to Week 3 (section 8) |
| W2-SK-09 | Hygiene: fix the stale line in `llm/WEEK1_REPORT` (R-NK-03, due Mon 8 Dec), remove the leftover `docker-ollama-1` container, confirm the CPU compose request is closed once W2-NK-07 lands | P2 | 0.25 | none | none | Docs lines fixed; no stray container | Tue 8 Dec | TODO |
| W2-SK-10 | **APPROVE with no policy results is blocked** (reassigned from W2-NK-04): in `store/decisions.py` a missing HARD result counts as UNKNOWN; Tier 1 review by Nikhil | P0 | 0.5 | W2-NK-03 (bundle) and W2-SK-02 | none | A run with zero policy results and a human APPROVE returns `E-DEC-006`; a run where every HARD result PASSes still approves; existing decision tests unchanged | Mon 14 Dec | TODO |

**Not in Week 2, scheduled for Week 3 (needed for Week 4 feature-complete on Fri 25 Dec).** Nothing is dropped.
| ID | Task | Pri | Days | Target week | Reason for the order |
|---|---|---|---|---|---|
| W3-SK-01 | Challenger layer 2: LLM critique (inputs are claims and evidence ids only); drop objections with unknown or empty ids; **the same text checks as CAM text** (closes the S5 gap: "sanctioned limit is 99999999 rupees" passed with a valid id); force origin LLM, severity at most MEDIUM, OVERRIDABLE, INFERRED; de-duplicate against the checklist; keep at most 5 | P1 | 1.0 | Week 3 | advisory only; the checklist already carries the blocking logic |
| W3-SK-02 | CAM Writer LLM rewording of a section's claims, placeholders kept, verifier on every sentence, template fallback | P1 | 0.75 | Week 3 | polish only; the template CAM is the safe path |
| W3-SK-03 | Support Nikhil's Structuring agent (review, answer questions on the policy parameters); model benchmark with Sathwik's GPU numbers | P1 | 1.0 | Week 3 | final model pair is chosen from the benchmark, not now |

**Notes for Saket's Claude Code**
- Do not edit `contracts/`, the store, the orchestrator or `kernel/` outside your own modules; need a change? write a CCR or a request to Nikhil.
- The LLM never computes, changes or outputs a number, and never writes to the store. Every model text passes your own checks first.
- Policy numbers stay SYNTHETIC and labelled; never present them as a real bank's policy.
- Applicant name and other document text are untrusted: never in `LLMRequest.variables`; only a code-filled text placeholder in a CAM sentence.
- Scope warning: if W2-SK-05 runs over, move W2-SK-07 and W2-SK-08 to Week 3 yourself and tell Nikhil on Wednesday. Never cut W2-SK-02 to W2-SK-06.

<!-- SECTION:RISHITH -->
### 6.5 RISHITH (API and officer UI, Credit-Risk agent, docs, weekly deck)
Starting point (Week 1, verified in his guide): API real on both the DEV ONLY services and the real store (159 tests, 14 operations on 13 paths, login and decision rules enforced), React shell real (login, case list, case detail and review summary, synthetic banner; 59 vitest), scorecard engine real (147 tests), identity checks and fact table built but **not called by any agent**, Credit-Risk agent an honest stub, setup guide and demo script done. **Not built:** the decision screen, evidence viewer, upload screen, audit viewer, the real Credit-Risk agent. No case has yet reached review through a real worker.
**Capacity check:** his own estimate is 6.5 days (agent 2, decision screen 2, evidence viewer 1, upload screen 1, adapter fallbacks 0.5), with no buffer. Two of those items cannot start in Week 2: the evidence viewer and the upload screen need Hansika's evidence and upload routers, which are Week 3 (W3-HK-06, W3-HK-02). Moving them to Week 3 and adding the weekly deck, the ADRs and a real-worker API test gives **6.5 days against 5**. Over by 1.5 days; the cut line is stated below and the rest is decided in section 8.
**Two things to know before starting.** (1) The real Credit-Risk agent reads parsed KYC, Udyam, bureau and application data. Hansika's parsers for those arrive in Week 3, so in Week 2 the agent runs on the canonical fixtures through `CaseReader`; the parsed-document path is wired in Week 3 (W3-RS-01). (2) A strict real run is INCONCLUSIVE until Sathwik's real Fraud agent exists (Fri 11 Dec); until then the agent is tested with injected fraud counts, labelled as test input.

| ID | Task | Pri | Days | Depends on | Fallback | Done when (acceptance test) | Due | Status |
|---|---|---|---|---|---|---|---|---|
| W2-RS-01 | Start-of-session checklist and acknowledgement; answer R-HK-02 (bureau row counting); confirm the estimate above | P0 | 0.25 | none | none | Acknowledgement posted; R-HK-02 answered in the requests table by Wed | Mon 7 Dec | TODO |
| W2-RS-02 | **Real Credit-Risk agent** (`IS_STUB = False`): read bureau, KYC, Udyam, application, Cash-Flow metrics and OPEN Fraud findings through `CaseReader`; `build_fact_table`; identity checks; scorecard; adapter; write the `RiskAssessment`, the `KYC_MATCH` and `UDYAM_VALID` facts and the findings `KYC_IDENTITY_MISMATCH`, `KYC_IDENTITY_POSSIBLE`, `UDYAM_INVALID`, `BUREAU_MISSING_THIN_FILE`, `BUREAU_STALE`, `RISK_INCONCLUSIVE`; no LLM; failure ladder (thin file, INCONCLUSIVE on missing data, fail closed on a bad or hash-mismatched scorecard) | P0 | 2.0 | Fixtures (exist); real Cash-Flow metrics (Sathwik W2-SW-03, Tue); real Fraud agent (Fri) | test fraud counts injected and labelled; the stub stays registered until his PR is merged | Scenarios A, B, C through the real agent: A grades A (with injected zero fraud counts), C gives exactly A's facts (document text cannot move the grade), B is capped by an injected CRITICAL or HIGH fraud count; missing facts give INCONCLUSIVE and Policy's "risk grade available" rule then blocks; the agent imports no LLM, store, ingestion, orchestrator or API module; same inputs give the same grade and scorecard hash; reruns of R4 profiles reproduce their Week 1 grades | Tue 8 Dec to Wed 9 Dec | TODO |
| W2-RS-03 | **Decision screen** (the 10 written rules): four binding values shown, every objection with class, severity and status as words, required text for an answered OVERRIDABLE objection (10 characters or more), HARD objections shown as "can only lead to reject or send back", Approve disabled while the packet says blocked (the server still decides), one idempotency key per attempt, submit-once button, stale error reloads the packet and asks for a fresh review, written reason for Reject and Send back, wording "Approve for sanction" and never anything about money, evidence chips on every memo sentence, deleted sentences shown as deleted | P0 | 2.0 | Review packet on the real store (exists); real objections from Saket (W2-SK-03, Wed) | the three dev-service cases A, B, C | Browser run of the three cases: A approve works; B refused (`E-DEC-002`) and reject works; C answer then stale-screen refusal (`E-DEC-001`) then missing reason (`E-DEC-007`) then success; a test proves no disbursal wording in the source; vitest for each rule; screenshots or a short recording of the three flows; "Fraud done" means the `BANK_TO_GST_RATIO` ratio exists and the run is `AWAITING_APPROVAL` | Thu 10 Dec to Fri 11 Dec | TODO |
| W2-RS-04 | Remove adapter workarounds as Nikhil's requests 5b, 5e, 5f, 5g land (W2-NK-09), one small PR each | P1 | 0.5 | W2-NK-09 (Thu) | keep the workarounds | Each removed workaround has its test passing against the real read; the adapter test count does not drop | Fri 11 Dec | CUT: moved to Week 3 (after W3-NK-02) |
| W2-RS-05 | API on a case completed by the **real worker** (no TEST ONLY helper): one integration test per scenario A, B, C through `POST /cases/{id}/runs`, review packet, decision | P1 | 0.5 | W2-NK-06 (real agents registered and integration test) | the TEST ONLY helper, labelled | Packet fields match the store for each scenario; B stays blocked through the API | Fri 11 Dec or Mon 14 Dec | TODO |
| W2-RS-06 | Weekly deck for the mentor in the editorial style (MASTER_PROMPT 13.3 and the deck style file): what is working, what is not, risks, demo clip; every claim marked WORKING, STUB or PLANNED | P0 | 0.5 | everyone's status blocks by Fri 16:00 | text-only draft | Deck PDF in `docs/team/` before the Friday freeze | Fri 11 Dec | TODO |
| W2-RS-07 | Docs: ADR 0004 (SQLite, WAL, no ORM), ADR 0005 (evidence ids and hashing) and `layering.md` (R-NK-02), docs-only PR; fix the R-3 setup troubleshooting line (the tests run only in the dev container, Python 3.13 fails one snapshot test) | P2 | 0.5 | none | Week 3 | Docs PR merged; troubleshooting line no longer marked PLANNED | Fri 11 Dec (moves to Week 3 first if the week runs over) | CUT: moved to Week 3 (section 8) |
| W2-RS-08 | Decide with Nikhil and Sathwik, in the requests table, the two open scorecard questions: P12 (raise `min_scored_weight_pct` from 70 to 80, because 30% missing data still got a grade) and the severity of circular trading (label says at least HIGH, which caps at D; the plan expected CRITICAL, which caps at E). Any change goes into the scorecard file so it is covered by the hash | P1 | 0.25 | Sathwik W2-SW-07 | leave as is and document | Decision recorded in `DECISIONS_LOG`; scorecard hash changed only if a number changed; R4 reruns repeated | Wed 9 Dec | TODO |

**Cut line for Rishith if the week runs over:** drop W2-RS-07 first, then W2-RS-05, then W2-RS-04. Never cut W2-RS-02, W2-RS-03 or W2-RS-06.

**Not in Week 2, scheduled for Week 3.** Nothing is dropped.
| ID | Task | Pri | Days | Target week | Reason for the order |
|---|---|---|---|---|---|
| W3-RS-01 | Credit-Risk agent reads the **parsed** KYC, Udyam, bureau and application documents once Hansika's parsers land (W3-HK-05); remove the fixture reads | P0 | 0.5 | Week 3 to 4 | upstream parsers are Week 3 |
| W3-RS-02 | Evidence viewer on Hansika's evidence router (chips open the source page and row; text only, never HTML) | P1 | 1.0 | Week 3 | needs W3-HK-06; fallback is the dev view |
| W3-RS-03 | Upload screen on Hansika's upload router, including the OCR wording function (T-UI-15): "Lowest page confidence", "Pages flagged for review", one neutral note, never a threshold comparison; password prompt with the 3-attempt count | P0 | 1.0 | Week 3 | needs W3-HK-02; the officer's first screen in the live demo |
| W3-RS-04 | Audit viewer screen and chain-verify button (admin) | P1 | 0.75 | Week 3 | the demo's closing step is currently API-only |
| W3-RS-05 | Accessibility check with a real tool (contrast and keyboard path, screen-reader pass on the decision screen) and a browser check on the demo machine | P2 | 0.5 | Week 4 | last browser check was 3 Dec |
| W3-RS-06 | Store-backed login lockout (survives restart) and a general rate limiter (`E-API-004` is reserved) | P2 | 0.75 | Week 4, only if time | a restart currently clears lockouts; demo risk is covered by the written recovery step |

**Notes for Rishith's Claude Code**
- Never write a loan decision in the API or the UI: the store decides; the API maps its refusals to `E-DEC-00x` and the UI shows the server's error.
- No `float` in scoring or in any money path; all money goes through `formatInr` from integer paise.
- Document text always renders as plain text; no raw HTML anywhere. The synthetic banner stays on every screen.
- Never run tests on the host Python; use the dev container.
- Scorecard numbers are SYNTHETIC and labelled; a change to any number needs a recorded decision and changes the scorecard hash.
- Do not edit `contracts/`, the store, or other owners' modules; need a change? write a request or a CCR.

## 7. REQUESTS BETWEEN OWNERS
| # | From | To | Request | Needed by | Status |
|---|---|---|---|---|---|
| R-NK-01 | Nikhil | Saket | Structuring handover note (inputs from Policy, binding-constraint rule, open questions), one page | Mon 7 Dec 12:00 | OPEN |
| R-NK-02 | Nikhil | Rishith | ADR 0004 (SQLite, WAL, no ORM), ADR 0005 (evidence ids and hashing), `docs/architecture/layering.md` (P2, after his own P0) | Fri 11 Dec | OPEN |
| R-SW-01 | Sathwik | Nikhil | Decide: (1) `PERIOD_GAP` (Intake lists gaps in the uploaded documents) vs `MISSING_FILING` (Fraud raises the cross-document finding): proposed split as stated; (2) `BANK_TO_GST_RATIO` stays on raw business credits so the scorecard reads one stable value; (3) the exact wording of the `T-A69-01` replacement tests | Mon 7 Dec | ANSWERED Sun 6 Dec (7.1) |
| R-SW-02 | Sathwik | Hansika | Intake findings (`HIDDEN_TEXT`, `TAMPER_METADATA`, `BALANCE_BREAK`) as real output for the Fraud integrity summary | Wed 9 Dec (fallback: fixtures) | OPEN |
| R-SW-03 | Sathwik | Nikhil | The four `T-A69-01` tests also need Fraud's RANGE `BANK_TO_GST_RATIO`, so they cannot pass in the Cash-Flow PR (W2-SW-03) alone. Proposal: W2-SW-03 keeps the markers (strict xfail stays green) and proves the five Cash-Flow metrics in a new test next to them; the markers come off in the W2-SW-04 PR, where the Fraud agent (still `IS_STUB = True`, no detectors) writes only the one RANGE ratio from `kernel/recon`. Agree, or name another order | Tue 8 Dec | OPEN |
| R-SW-04 | Sathwik | Nikhil | How does a `REQUEST_RECHECK` reach Cash-Flow? `AgentInput` carries only `inputs_ref: Mapping[str, str]` and `CaseReader` has no `messages()`. Needed for `TOTAL_INFLOW_ADJ` in W2-SW-03 and for the loop in W2-NK-05. Meanwhile the re-check maths is a pure kernel function, tested directly, and the agent writes no `TOTAL_INFLOW_ADJ` without a message | Wed 9 Dec | OPEN |
| R-SW-05 | Sathwik | Nikhil | The generator's financial statements carry no F evidence id for `current_maturities_ltd_paise` (A and C: field_ev_ids has 4 keys, not this one), so `DSCR` 3.3333 cites 3 of its 4 inputs. Add the field's evidence in the generator (with W3-NK-03 is fine). Meanwhile the metric cites the ids that exist and the kernel reports the missing field; DSCR is not made INCONCLUSIVE, because that would change scenario A's grade without your decision | Fri 11 Dec | OPEN |
| R-SW-06 | Sathwik | Nikhil | W2-SW-12 asks me to edit `synthetic/generator/`, which board 8.2 rule 4 keeps with you only (ground-truth independence; CODEOWNERS). Please (a) record the exception in `DECISIONS_LOG.md` (scope: the five non-fraud fields only; labels and every fraud-relevant field stay yours) and either add a CODEOWNERS line or confirm you review the PR as Tier 1; (b) decide the GSTIN state code: `00` looks deliberate (it can never be a real GSTIN, MASTER_PROMPT 3.7); a real state code plus the `SYNTH` body is still not a valid PAN shape, but say which code and that you accept it; (c) confirm the bureau `history_months` meaning with Rishith's R-HK-02 answer | Tue 8 Dec | ANSWERED Sun 6 Dec (relayed by Sathwik): (a) exception for W2-SW-12 only, exactly the five fields listed in the row; Nikhil reviews the PR as Tier 1; the exception ends when it merges; (b) state code 36, check digit kept invalid on purpose; generator tests: every generated GSTIN fails the real checksum (algorithm inside the test only) and the embedded PAN matches `[A-Z]{5}[0-9]{4}[A-Z]` with holder-type letter (4th character) in P C H F A T B L J G; (c) `history_months` = months of credit history in the bureau report as the scorecard reads it (thin file under 6 months); Rishith's R-HK-02 answer wins if it differs. DECISIONS_LOG entry: Nikhil's to add |
| R-HK-01 | Hansika | Nikhil | Wire `ctx.ingest` to the real `IngestionService` when the Intake agent lands (part of W2-NK-06); accept that the real Intake agent may finish Mon 14 Dec | Wed 9 Dec | OPEN |
| R-HK-02 | Hansika | Rishith | Is counting printed bureau account rows acceptable extraction for `history_months` and the 30-day and 90-day delinquency counts, or must they be read only from a printed summary? | Wed 9 Dec | OPEN |
| R-SK-01 | Saket | Nikhil | Bundle available on `ctx` and Policy agent registered (W2-NK-03) by Tue 8 Dec evening; objection gate (W2-NK-05) by Thu for W2-SK-06 | Tue 8 Dec | OPEN |
| R-SK-02 | Saket | Sathwik | Final metric names and the INFLOW_CONCENTRATION definition for CAM claims and `POL-CON-001`; the xfail replacement wording if it changes a claim | Wed 9 Dec | OPEN |
| R-RS-01 | Rishith | Nikhil | Requests 5b, 5e, 5f, 5g (W2-NK-09, Thu); scenario B non-bank documents and `history_months` in the generator (W2-NK-10, Thu); `.env.example` and the `api:` and `scoring:` config sections | Thu 10 Dec | OPEN |
| R-RS-02 | Rishith | Sathwik, Nikhil | Which severity does the Fraud agent emit for circular trading (HIGH caps at D, CRITICAL caps at E)? Decide in W2-RS-08; the demo line depends on it | Wed 9 Dec | OPEN |
| R-NK-03 | Nikhil | owners | Fix stale lines in Week-1 docs: `llm/WEEK1_REPORT` (Mon 8 Dec), `finance/STATUS` row 42, `finance/WEEK1_REPORT` line 6, `ingestion/WEEK1_REPORT` line 5 (0.2.6), `slides/outline_week1.md` line 31 | Fri 11 Dec | OPEN |

### 7.1 Answers to requests (decided by Claude on Nikhil's delegation, Sun 6 Dec 2026; Nikhil may overrule in `DECISIONS_LOG`)
**R-SW-01 (Sathwik to Nikhil), decision D-R1: all three accepted, with the rules below written down so no one has to guess.**

**(1) `PERIOD_GAP` versus `MISSING_FILING`: split accepted, one fact gets one finding.**
| Case | Code | Raised by | Notes |
|---|---|---|---|
| A month or period is missing **inside a series of the same document type** the officer uploaded (for example GST-3B for Apr and Jun but not May, or a bank statement whose dates skip a month) | `PERIOD_GAP` | Intake (Hansika) | params must name the document type and the missing period |
| A GST period is **inside the comparison window** (the window the bank statement and application cover) but **outside the uploaded GST series**, or no GST return was uploaded at all | `MISSING_FILING` | Fraud (Sathwik) | basis MISSING; reconciliation for that period is INCONCLUSIVE |
- Fraud never re-raises a `PERIOD_GAP`. For that period the reconciliation is INCONCLUSIVE with reason `PERIOD_GAP`, citing Intake's finding id (the same rule as scan findings: Intake raises, Fraud consumes).
- Saket's checklist row `CHK_GST_MISSING` triggers on **either** code when the document type is GST, so the officer sees one objection either way.
- If the existing `PERIOD_GAP` finding params cannot carry the document type and the missing period without a contract change, Hansika writes a small CCR (Tier 1, Nikhil decides within one working day). Until then she puts both in the finding's existing text-free params keys, and Sathwik tests against a fixture.

**(2) `BANK_TO_GST_RATIO` stays on raw business credits.** Accepted. Reason: the scorecard and Policy read one stable value, and the contract (decision A6) allows exactly one RANGE metric for it. Credits that Fraud flags (round-trips, cycles) are not subtracted from the metric. They appear as the finding's params (for example `flagged_credits_paise` and `adjusted_diff_bp`) and in the severity rule (one level higher when a round-trip sits on the same credits, cap CRITICAL). `TOTAL_INFLOW_ADJ` remains a separate Cash-Flow metric and is not used for this ratio.

**(3) The four strict expected-failure tests (`T-A69-01`, one per scenario): do not rewrite them.**
- Remove only the `xfail(strict=True)` marker and its reason string, in the same PR that makes the real Cash-Flow agent pass them (W2-SW-03). Keep the test ids, names and assertions unchanged.
- If an assertion fails for a real reason once the agent is real (for example scenario B's three-month statement makes `BOUNCE_COUNT` PARTIAL where a test expects a complete value), do not edit the assertion. Report it in the status block and in a request to Nikhil, who decides whether the test or the scenario is wrong.
- New cases (PARTIAL, INCONCLUSIVE, an unreadable statement) are added as new tests next to them, never as replacements.
- The PR description lists the four test ids and pastes the before and after pass counts: before, 4 xfailed; after, those four passing, with no other xfail added.

**R-SW-03 (Sathwik to Nikhil): ANSWERED, agree.** The 4 xfail markers stay in the Cash-Flow PR; a new test proves the five Cash-Flow metrics beside them; the markers (never the assertions) come off in the W2-SW-04 PR with Fraud's RANGE `BANK_TO_GST_RATIO`. The G2a line "four xfailed tests now passing" moves to Wed 9 Dec.

**R-SW-04 (Sathwik to Nikhil): ANSWERED, no CCR.** The graph reads the `REQUEST_RECHECK` message from typed state and passes `inputs_ref` entries `recheck_message_id` and `recheck_ev_ids` (comma-separated). Cash-Flow validates the ids (an unknown id or a debit gives INCONCLUSIVE plus an error).

**R-SW-05 (Sathwik to Nikhil): ANSWERED, agree.** `DSCR` keeps citing the 3 existing input ids and stays OK. The generator gets the missing F evidence id for `current_maturities_ltd_paise` in W3-NK-03 (Nikhil's task). Priority P1, due Week 3 (not Fri 11 Dec). Before the final demo every number must trace to all of its inputs. **Update (6 Dec, later):** this item now belongs to W2-SW-12 (Sathwik, P1, 1.0, due Fri 11 Dec) and is removed from W3-NK-03.

**R-SW-06 (Sathwik to Nikhil): ANSWERED.**
(a) Exception granted: Sathwik edits `synthetic/generator/` for W2-SW-12 only, limited to: bureau `kind` and `history_months`; evidence for name, PAN, GSTIN and commencement date; Udyam format; GSTIN state code; the F evidence id for `current_maturities_ltd_paise`. Tier 1 review by Nikhil. The exception lapses when that PR merges. Fraud injection and scenario definitions stay with Nikhil.
(b) GSTIN state code: use 36. Keep the check digit invalid on purpose (privacy rule MASTER_PROMPT 3.7, and Rishith's validator does not check it). Add generator tests: every generated GSTIN FAILS the real GSTIN checksum (the algorithm lives inside the test only); the embedded PAN matches the pattern with a valid holder-type letter.
(c) `history_months` = months of credit history in the bureau report as the scorecard reads it (thin file: under 6 months). Rishith's definition governs.
Fraud ratio rule ("Fraud finished this run") accepted. The real Intake agent's acceptance test (W2-HK-06) gains: a case with no applicant bank statement ends INCONCLUSIVE or blocked and never reaches `AWAITING_APPROVAL`. Rishith's W2-RS-03 gains: "Fraud done" means the ratio exists and the run is `AWAITING_APPROVAL`.

**W2-RS-08 DECIDED (6 Dec 2026).**
- **Q1 (P12):** `min_scored_weight_pct` goes from 70 to 80; scorecard version 1.1.0. Condition: a test that scenarios A and C score with all factors present. Rishith's PR lands by Tue 8 Dec, before `load_scorecard()` pins `SCORECARD_V1_HASH` (W2-NK-03b).
- **Q2 (R-RS-02):** an EXACT cycle gives CRITICAL (grade cap E, and `E-DEC-002` refuses scenario B). A POSSIBLE match is at most MEDIUM and never caps the grade. Sathwik implements it in the Fraud agent (W2-SW-07).

**R-SW-07 CORRECTION (Nikhil, 7 Dec 2026):** my reason for the R-SW-07 answer was wrong. Scenarios A and C have a 12-month applicant bank statement (1 Apr 2025 to 31 Mar 2026), one whole-FY GSTR-3B, and ITR and FS for FY2025-26. An ITR or FS vs GST check would align over the FY and give 5.0x. The decision stands: nothing is built, and W2-SW-09 stays conditional. New W3-NK-03 item: the generator's ITR and FS revenue follow GST turnover on the clean scenarios (A and C), so the clean case is consistent. If an ITR check is built before that, A would get a false `ITR_MISMATCH`.

**R-SW-08 (Sathwik to Nikhil): ANSWERED.**
(a) A private generator helper computes the valid GSTIN check character and writes the next one in base 36 (deterministic, no extra RNG draw, so no other value moves); the test keeps its own independent copy of the algorithm. This relaxes the earlier "algorithm only in the test" rule.
(b) Sathwik bumps `GENERATOR_VERSION` to 0.2.0 and regenerates the labels in his PR; the label diff may show only the version field and new fields.
(c) PAN holder letter C for private limited companies (not T), because Rishith's KYC compares the letter with the entity type.
All three stay inside the W2-SW-12 exception.

**Integration was red (7 Dec 2026).** `integration` was red from #80 (2d54b1d) until the fix PR #102 merged. Cause: #80 x #84. #80 makes `CaseReader.findings()` hide SUPERSEDED findings, and #84's `test_t_pag_14` read the superseded finding through it. Fix: the test reads the raw findings listing (Nikhil's one-time exception to file ownership; no assertion weakened). Lesson: a PR that changes a shared reader method must grep the tests for callers (CONTRIBUTING, "Before you merge").

**POL-RSK-001 trace closed (Nikhil, PR #81):** `RISK_GRADE_AVAILABLE` is a BOOL (`get_risk_assessment` is not None). It is False with no assessment, so the HARD rule FAILs, which is correct. Real bug: an INCONCLUSIVE grade counts as available. Saket fixes it in `case_facts.py`.

**"Fraud finished this run"** means a `BANK_TO_GST_RATIO` metric with RANGE scope exists for the run, in any status. A failed Fraud shows through `CHK_AGENT_FAILED`. Sathwik confirms that Fraud always writes it.

**Policy stage (Saket, PR #84):** the stage of Policy (pass 1 or pass 2) is passed in by the graph (two nodes), not inferred from whether a proposal exists. Reason: after a Fraud re-route the old proposal is still in the store, so pass 1 would run as pass 2.

**Structuring answers (Saket, handover note section 5, PR #83):**
1. `DSCR_PROFORMA`: Structuring writes it as a CALCULATED metric using the existing `dscr_proforma` formula, `agent=STRUCTURING`, the same period on every run, via the metric replace path, so a Fraud re-route creates no duplicate. Policy pass 2 reads it from `CaseReader.metrics()`.
2. Node order: Structuring, Policy pass 2, Challenger. Policy runs twice. A Fraud re-route re-runs Structuring and pass 2.
3. `NONE_FEASIBLE`: keep the requested tenure, amount 0, `sanctionable=False`. A missing risk grade also gives `NONE_FEASIBLE`.
4. `cfads_annual_paise` is OPEN. No metric code carries CFADS. Existing debt service can come from `EMI_OUTFLOW` x 12. Recommended: a small CCR adding `CFADS_ANNUAL` as a Cash-Flow metric. Wait for Sathwik's R-SK-02 answer; if there is none by Wed 9 Dec 12:00, Nikhil writes the CCR.
5. Requested tenure below 12: round up to 12 and record `TENURE_LIMIT`. Otherwise the nearest allowed tenure at or below the request.
6. CONSERVATIVE scenario: accepted, with a property test (never larger than RECOMMENDED, DSCR never lower).

## 8. CAPACITY, CUTS AND HANDOFFS
Written by Claude on Nikhil's delegation on Sun 6 Dec 2026 ("you take care of everything"). Every decision below is recorded as a decision (D-8.x) so Nikhil can overrule any of them in `DECISIONS_LOG`. Nothing is dropped silently: each item is moved (with a new ID and a date), reassigned, or put on the conditional list in 8.7 with a decision date.

### 8.1 The numbers (working days; a day is about 6 focused hours)
Capacity for each person is 5 days in Week 2 plus 2 "tail" days (Mon 14 and Tue 15 Dec, see 8.3), minus meetings and rework. Nikhil also loses about 1.5 days a week to reviews and merging, so his building time is about 3.5 days a week.
| Person | Week 2 rows as first written | Of which P0 | Fits in 5? | What the cut and handoffs do |
|---|---|---|---|---|
| Nikhil | 12.25 | 6.25 | No (about 3.5 building days) | P1 rows moved or reassigned; one P0 row reassigned (NK-04); owners register their own agents. Week 2 plus tail now about 6.25 days (5.0 plus W2-NK-12 at 1.0 plus W2-NK-03b at 0.25) against about 5.0 available, so about 1.25 days over; cut order unchanged (the first row to move out of Week 2 is W2-NK-06) |
| Sathwik | 8.75 | 5.75 | No | P0 rows 01 to 06 (4.75) by Fri 11, Fraud agent Mon 14, P1 rows moved to Week 3 and 4 |
| Hansika | 6.5 | 6.5 | No | rows 01 to 05 (5.0) by Fri 11, evidence builder and real Intake agent Mon 14 to Tue 15 (1.5), parser guide (0.5) |
| Saket | 7.5 | 5.5 | No | rows 01 to 05 (5.0) by Fri 11, proof test and NK-04 in the tail, client and replay moved to Week 3 |
| Rishith | 6.5 | 4.75 | No | rows 01, 02, 03, 06, 08 (5.0) by Fri 11, real-worker API test in the tail, rest moved |
| **Team** | **41.5** | | | demand was 16.5 days over capacity before any cut |

Three-week check (Week 2, Week 3, Week 4 = 15 working days each, Mon 7 to Fri 25 Dec), counting only tasks that exist on this board. Week 3 and Week 4 boards are written on Fri 11 Dec, so some new work will appear and the buffers below are what pays for it.
| Person | Known demand after the plan (committed, without P2 and conditional) | Capacity (after meetings; Nikhil after reviews) | Buffer | Verdict |
|---|---|---|---|---|
| Nikhil | 11.75 (6.25 Week 2 and tail, NK-09 1.0, generator 1.0, Structuring 3.5; unchanged by W2-SW-12 and R-SW-05, which were never counted in his 1.0) plus 1.0 conditional | 11.4 | about -0.35 (over) | **tight; the bottleneck of the team** |
| Sathwik | 13.75 (P0 5.75, P1 2.5, benchmark 1.0, GST-3B and statements parsers 2.0, chaos suite 1.5, W2-SW-12 generator batch 1.0) plus 2.5 conditional | 13.5 | about -0.25 (over) | **over; the conditional bundle does not start; W2-SW-12 returns to Nikhil if he is a day behind at Wed 18:00** |
| Hansika | 13.25 (Week 2 and tail 7.0, scanner 1.5, upload 1.5, classification 1.0, evidence router 0.75, OCR 1.5) plus 1.5 P2 layouts | 13.5 | about 0.25 (about 1.75 without OCR slipping) | **tight; protect her focus** |
| Saket | 12.25 (Week 2 and tail 6.25, client and replay 1.75, Week 3 items 2.75, LLM wiring 1.5) | 13.5 | about 1.25 | OK |
| Rishith | 11.75 (Week 2 and tail 5.5, adapter cleanup 0.5, Week 3 items 3.25, parsers 2.5) plus 1.75 P2 | 13.5 | about 1.75 | OK |

### 8.2 Rules used to decide
1. Nothing that is a Virtusa hard rule, a safety invariant, or a P0 demo step is cut. P0 work is ordered by dependency, not by size.
2. Work moves toward the person with three-week slack (Saket, Rishith, Sathwik), not toward the person who is already full.
3. A handoff happens only when the receiver knows the subject and has a written interface to build against. Parsers go to the people who consume their output.
4. Ground-truth independence is kept: Nikhil stays the author of the labels and the generator. No one else edits them.
5. Claims follow reality. Anything on the conditional list (8.7) that is not built by its decision date is removed from the deck and the README as a claim, and listed as a known limitation.

### 8.3 Re-baselined team gates (decision D-8.1)
The original Week 2 gate asked for twelve things by Fri 11 Dec, which the numbers above show is not possible. The gate is split in two; both are real gates, with the same rule (green `make check`, scenarios A, B, C run, status blocks pasted).
| Gate | When | What must be true |
|---|---|---|
| **G2a "spine"** | Fri 11 Dec 22:00 (tag `week2-done` as now) | Real Cash-Flow metrics and the four xfailed tests passing. Policy bundle wired, real hash, Policy pass 1 real. SUPERSEDED step in the store. Reconciliation core, party matching, round-tripping and bounded cycle search merged. Bank-statement core and one layout parse rendered PDFs. Credit-Risk agent real (injected fraud counts). Policy pass 2 and findings. Challenger checklist (11 rows) with its entry-43 test. CAM Writer template-only path. Objection gate in the orchestrator with scripted test agents. Decision screen working on the dev cases. |
| **G2b "tail"** | Tue 15 Dec 18:00 (tag `week2-tail-done`; one extra promotion to `main` after the same checks) | Real Fraud agent detects scenario B with transaction `ev_ids` on every cycle edge and reports `MULTIHOP_NOT_ASSESSABLE` for the single-account variant; re-route loop on the real Fraud agent; real Intake agent through `ctx.ingest`; APPROVE with no policy results blocked (E-DEC-006); proof that an LLM cannot override a HARD rule through the real graph; A, B, C green end to end with real agents; decision screen finished. |
Moved out of the Week 2 gate: the per-agent timeout (now Week 4, see 8.4) and "API on the real lifecycle" is partly G2b (the real-worker API test).

### 8.4 Changes per person (decisions D-8.2 to D-8.8)
**Nikhil**
| Row | Decision | New ID and date |
|---|---|---|
| W2-NK-04 (APPROVE with no policy results blocked) | **Reassigned to Saket** (he owns Policy; Nikhil reviews as Tier 1) | W2-SK-10, Mon 14 Dec |
| W2-NK-05 (gate and loop) | Split: gate with scripted agents by Fri 11; loop on the real Fraud agent in the tail | stays W2-NK-05, due Fri 11 (gate) and Tue 15 (loop) |
| W2-NK-06 (register real agents, A/B/C integration test) | **Each owner registers their own agent in their own PR** (one line, Tier 1 review). Nikhil writes only the cross-agent A/B/C test (0.5). The stub-status inconsistency fix moves to Week 3 | stays W2-NK-06 at 0.5, due Tue 15 |
| W2-NK-07 (budgeted `LLMPort`, cache wiring, CPU Ollama compose service) | **Reassigned to Saket** (he specified it and owns `llm/`); Nikhil reviews the orchestrator and compose changes as Tier 1 | W3-SK-04, Week 3 |
| W2-NK-08 (real per-agent timeout) | Moved to Week 4; design note only in Week 3. The demo keeps the 15-minute heartbeat cap and says so. Conditional on 8.7 | W3-NK-04 (design 0.5), W4-NK-01 (build 1.0) |
| W2-NK-09 (CCR-005 items 5b, 5e, 5f, 5g) | Moved to Week 3 start; Rishith keeps his workarounds meanwhile | W3-NK-02, Mon 14 Dec to Wed 16 Dec |
| W2-NK-10 (generator realism, scenario B non-bank documents) | Moved to Week 3 and reduced: B non-bank documents and name variants first (1.0); realistic narrations only if time. Sathwik keeps labelling F3 and F4 as "same-author, synthetic" until then | W3-NK-03, Wed 16 to Thu 17 Dec |
| W2-NK-11 (hygiene) | Reduced to the minimum on Mon 7 Dec (`.gitignore` binaries, the 13 in entry 43, answer Hansika's order); the rest at Week 3 | stays W2-NK-11 at 0.25 |
| Structuring agent | Stays with Nikhil in Week 3 (3.5 days), as he decided on 6 Dec. Sathwik is the fallback owner if Nikhil is more than 1 day behind on Wed 16 Dec | W3-NK-01 |
| Chaos suite (kill -9 at each node) | **Reassigned to Sathwik** (he has the test harness habits and the benchmark runner); Nikhil writes the list of kill points (0.25) | W3-SW-02 (1.5), Week 4 |
| Red-team corpus review | Moved to the hardening window Sat 26 to Thu 31 Dec | later |
| W2-NK-12 (worker entry point; new row) | **Added on 6 Dec 2026** because W2-RS-05 (API test on a real-worker case) and gate G2b need a real worker. It adds 1.0 day to Nikhil's Week 2 and tail (8.1 now shows about 6.25 days against about 5.0 available, including W2-NK-03b at 0.25). **If Nikhil is over capacity, the first row to move out of Week 2 is W2-NK-06.** | W2-NK-12, 1.0, due Tue 15 Dec |

**Sathwik**
| Row | Decision |
|---|---|
| W2-SW-01 to 06 | Committed for Fri 11 Dec (4.75 days). |
| W2-SW-07 (real Fraud agent) | Mon 14 Dec (1.0). Needs Nikhil's SUPERSEDED step (Tue 8) and the loop (tail). |
| W2-SW-08, 10, 11 | Moved to Week 3 and 4 (2.5 days), same IDs. |
| W2-SW-09 (ITR and statements vs GST) | Moves into the conditional bundle in 8.7 together with the GST-1 and ITR parsers. |
| **New:** W2-SW-12 generator batch (bureau report kind and history months, evidence ids, Udyam format, GSTIN state code, F evidence id for `current_maturities_ltd_paise`; R-SW-05 moved here from W3-NK-03) | 1.0 day, due Fri 11 Dec, after W2-SW-04; returns to Nikhil if Sathwik is more than a day behind at Wed 18:00 | W2-SW-12 |
| **New:** W3-SW-01 GST-3B parser and financial-statements parser, with a minimal PDF renderer each, built on Hansika's parser guide (R-HK-03) | 2.0 days, Wed 16 to Fri 18 Dec. Reassigned from Hansika (W3-HK-04). He consumes the parsed output in the reconciliation and DSCR. |
| **New:** W3-SW-02 chaos suite (`tests/chaos/`): kill the worker at each node, restart, same final state, no duplicate rows, hash chain verifies | 1.5 days, Week 4 (reassigned from Nikhil's parked list). Needs Nikhil's list of kill points. |

**Hansika**
| Row | Decision |
|---|---|
| W2-HK-01 to 05 | Committed for Fri 11 Dec (5.0 days). Cut order if the week runs over: first the generic fallback (keep the profile), then the hidden-text variant of the renderer (moves to the scanner task). |
| W2-HK-06 | Evidence builder and real Intake agent Mon 14 to Tue 15 Dec (1.5). Part of G2b. |
| **New:** R-HK-03 parser guide | 0.5 day on Tue 15 Dec: one interface, one example (the bank parser), a short "how to add a document parser" note and how to add a renderer. Needed before Sathwik and Rishith start. |
| W3-HK-04 (GST-3B, financial statements) | **Reassigned to Sathwik** (W3-SW-01). |
| W3-HK-05 (KYC, Udyam, bureau, loan application) | **Reassigned to Rishith** (W3-RS-07, 2.5 with renderers). He owns identity checks and the facts those parsers feed. |
| W3-HK-07 (GST-1, ITR) | Conditional bundle in 8.7. |
| W3-HK-01 (scanner), W3-HK-02 (upload), W3-HK-03 (classification), W3-HK-06 (evidence router), W4-HK-01 (OCR) | Stay with Hansika, in this order, Wed 16 Dec to Fri 25 Dec (6.25 days). W4-HK-02 extra layouts stay P2. |

**Saket**
| Row | Decision |
|---|---|
| W2-SK-01 to 05 | Committed for Fri 11 Dec (5.0 days). |
| W2-SK-06 (LLM cannot override a HARD rule, through the real graph) | Tail: Mon 14 to Tue 15 Dec (0.5), in G2b. |
| **New:** W2-SK-10 | **APPROVE with no policy results is blocked** (reassigned from W2-NK-04): a missing HARD result counts as UNKNOWN in the store's decision check (`store/decisions.py`); Tier 1 review by Nikhil; 0.5 day, Mon 14 Dec. Test: a run with zero policy results and a human APPROVE gives `E-DEC-006`; a run where all HARD results PASS still approves. |
| W2-SK-07, 08 (Ollama client, prompt registry, re-ask and replay) | Moved to Week 3 (1.75). |
| W2-SK-09 | Stays P2, Tue 15 Dec. |
| **New:** W3-SK-04 | Budgeted `LLMPort` per agent, cache and call-log wiring to the store, CPU-default `ollama` compose service pinned by digest, port not published (reassigned from W2-NK-07), 1.5 days. |
| W3-SK-01, 02, 03 | Stay in Week 3. |

**Rishith**
| Row | Decision |
|---|---|
| W2-RS-01, 02, 03, 06, 08 | Committed for Fri 11 Dec (5.0 days). |
| W2-RS-05 (API on a real-worker case) | Tail: Tue 15 Dec (0.5), in G2b. |
| W2-RS-04 (remove adapter workarounds) | Moved to Week 3, after W3-NK-02. |
| W2-RS-07 (ADRs, layering, setup line) | Moved to Week 3, first thing cut again if needed; hardening window at the latest. |
| **New:** W3-RS-07 | KYC, Udyam, bureau and loan-application parsers with minimal PDF renderers, on Hansika's parser guide. 2.5 days, Wed 16 to Wed 23 Dec. Reassigned from Hansika (W3-HK-05). Settles R-HK-02. |
| W3-RS-02, 03, 04 | Evidence viewer, upload screen, audit viewer stay. W3-RS-05, 06 stay P2. |

### 8.5 Order of work in Week 2 (what each Claude Code does first, and where the cut line is)
| Person | Mon 7 | Tue 8 | Wed 9 | Thu 10 | Fri 11 | Tail Mon 14 and Tue 15 |
|---|---|---|---|---|---|---|
| Nikhil | 01, 11 (minimum), board confirmed 12:00 | 02 (SUPERSEDED), 03 start | 03 (bundle, real hash), sync 18:00 | 05 gate with scripted agents | review, freeze, promote | 05 loop, 06 A/B/C test, review SK-10 |
| Sathwik | 01, 02 | 03 (Cash-Flow agent, flips the 4 xfails) | 04 (recon core) | 05, 06 | 06 finish, status block | 07 Fraud agent |
| Hansika | 01, start 02 | 02, 03 | 04 | 05 | 05 finish, status block | 06 (evidence builder, Intake), parser guide |
| Saket | 01 (note by 12:00), start 02 | 02 (pass 2, after the bundle lands Tue) | 03, 04 (Challenger, entry-43 test) | 05 (CAM Writer) | 05 finish | 06 (proof), 10 (NK-04), 09 |
| Rishith | 01, answer R-HK-02 | 02 | 02 finish, 08 (decisions) | 03 (decision screen) | 03 finish, 06 (deck) | 05 (real-worker API test) |
Cut line inside the week, applied automatically by each Claude Code at the Wednesday 18:00 check: anything that is not P0 and not in the table above goes to the next week; if a P0 row is more than half a day late, say so in the status block and in the Wednesday sync, and Nikhil decides what moves.

### 8.6 Wednesday 18:00 checkpoint (what Nikhil checks, and what happens if it fails)
| Check | Pass line | If it fails |
|---|---|---|
| Nikhil: SUPERSEDED merged, bundle wired (R-SK-01) | both merged or in review | Saket and Sathwik keep building against fakes; Nikhil drops W2-NK-05 loop work to the tail and does this first |
| Sathwik: Cash-Flow agent merged, xfails flipped | merged | Fraud agent moves to Tue 15 and W2-SW-06 (cycle search) is built in the tail |
| Hansika: bank core parsing rendered PDFs | W2-HK-04 passing on the clean PDF | the generic fallback is cut; the profile is built for the one layout only |
| Saket: Challenger checklist done | W2-SK-03 in review | W2-SK-05 starts with the CAM claims for scenario A only; B and C follow in the tail |
| Rishith: Credit-Risk agent in review | W2-RS-02 in review | decision screen keeps the dev data; the agent finishes in the tail |
Any person more than 1 day behind on P0 at Wed 18:00 triggers a 15-minute call that evening with Nikhil, and this section is updated in the same PR.

### 8.7 Conditional list: built only if capacity remains, with a decision date (decision D-8.9)
These are the items the numbers say we may not finish. Nothing here is hidden: each has an owner, a size and a date on which it is either started or removed from the claims.
| Item | Owner | Days | Decision date | If not built |
|---|---|---|---|---|
| GST-1 and ITR parsers (W3-HK-07) and the ITR and statements vs GST reconciliation (W2-SW-09) | Sathwik | 2.5 | Wed 16 Dec (after Hansika's guide) | the deck says "GST-3B and bank reconciliation only"; the other reconciliations are listed as known limitations |
| Real per-agent timeout (W4-NK-01) | Nikhil | 1.0 | Mon 21 Dec | the 15-minute heartbeat cap is documented as the limit; the chaos suite shows recovery |
| Realistic bank narrations in the generator (part of W3-NK-03) | Nikhil | 0.5 | Thu 17 Dec | F3 and F4 stay labelled "same-author, synthetic" |
| Extra bank layouts and a second GST layout (W4-HK-02) | Hansika | 1.5 | Mon 21 Dec | the claim stays "one bank layout plus a generic fallback" |
| Store-backed login lockout and rate limiter (W3-RS-06) | Rishith | 0.75 | Mon 21 Dec | documented: lockout resets on restart; recovery step stays in the demo script |
| OCR path (W4-HK-01) | Hansika | 1.5 | Mon 21 Dec | the demo uses text PDFs; the deck says OCR is designed and not built |
| Red-team corpus review | Nikhil | 1.0 | hardening window | the review is not claimed |
Review date for this whole list: Mon 21 Dec, when Week 4 starts.

### 8.8 Risks left after the cut (watch these)
1. **Nikhil is the bottleneck.** About 0.9 days of buffer across three weeks, and Week 4 is not planned yet. Mitigations: owners register their own agents; Tier 2 reviews by a teammate; Nikhil merges within the same day. If he is more than 1 day behind on Wed 16 Dec, Structuring goes to Sathwik (fallback owner).
2. **Hansika has no slack.** Her core path (renderer, bank parser, evidence builder, Intake, scanner, upload) is the spine of the live demo's first step. Do not give her new work; protect her days.
3. **Handoffs depend on one document.** Sathwik and Rishith start parsers on Wed 16 Dec and need Hansika's parser guide (Tue 15 Dec). If it slips, they start from the S4 spike code and the bank parser, and Hansika reviews.
4. **Week 2 is split into two gates.** The risk is that the tail becomes a habit. Rule: the tail is exactly Mon 14 and Tue 15 Dec; nothing else may move into it.
5. **No real worker has run a case yet.** The first honest end-to-end run is the G2b test. Treat any scenario failure there as the top priority on Tue 15 Dec.
6. **Hardware.** Saket has no GPU, Sathwik's GPU holds about 4 GiB, and the three other machines are unknown (open item for Nikhil). The demo never depends on the model.

## 9. STATUS BLOCKS (from Mon 7 Dec 2026 each person appends to their own file; format in MASTER_PROMPT 13.1)
Blocks written before Mon 7 Dec stay below. New blocks go in the file of the person, newest at the bottom:
- Nikhil: [status/nikhil.md](status/nikhil.md)
- Sathwik: [status/sathwik.md](status/sathwik.md)
- Hansika: [status/hansika.md](status/hansika.md)
- Saket: [status/saket.md](status/saket.md)
- Rishith: [status/rishith.md](status/rishith.md)

### Nikhil, Sun 6 Dec 2026 21:07 IST
Acknowledgement: Nikhil (architecture lead). P0 order: NK-01 and NK-11 minimum, NK-02, NK-03, then NK-05 (gate by Fri 11, loop in the tail) and NK-06 (A/B/C test, Tue 15). Dependencies: NK-05 loop needs Sathwik's real Fraud agent (fallback: scripted test agents). Estimate: 5.0 days of work (board 8.1) against about 3.5 building days a week plus 2 tail days, so it is tight; order of cuts is in nikhil.md rule 3.
Done: NK-01 (#77, #78 merged; #79 open for the D-R1 entry); Saket's handover note received (PR #83) and checked, open items in DECISIONS_LOG 47. NK-02 code done, #80 open. NK-03 code done, #81 open.
Evidence: `make check` on #80: 2172 passed, 4 xfailed in 178.52s; on #81: 2172 passed, 4 xfailed in 504.33s (each branch is 8 tests above the 2164 baseline; they are separate branches). Acceptance tests are named in the PR bodies.
In progress: NK-11 rest (Hansika's order, Sathwik's request 1, stale doc lines). Next: NK-05 gate with scripted agents, then merge and sync Tue 8 Dec.
Blocked: none.
Requests: R-SK-01 (bundle on `ctx`) is delivered once #81 merges; R-SW-01 answered in board 7.1.
Risks: (1) Tier 1 review of #80 and #81 is mine, so merge before Saket and Sathwik build on them; (2) no worker entry point exists, so nothing passes the bundle in production until one is built; (3) NK-05's loop depends on the real Fraud agent landing Mon 14.
Not verified: scenarios B and C with the real Policy agent; CI on #79 to #81; whether the real Policy agent passes `AgentInput` hash checks on a requeued run in a live worker.

Notes: PR chain (6 Dec 2026): #87 contains #88, and #88 contains #86. Merge #88 before #87 (merging #88 brings in #86).

### Sathwik, Sun 6 Dec 2026 21:20 IST (Week 2 acknowledgement)
Done: W2-SW-01 checks run (PR to follow); config keys `recon` and `cashflow` with `recon.tolerance_bp: 1000` confirmed in `config/app.yaml`; R-SW-01 answer read (7.1), not reopened.
Evidence: `make doctor`: "ALL PINNED PACKAGES MATCH", uv.lock sha256 `1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e`, Python 3.12.16. `make check` on `integration` `0c7a8db`: "All checks passed!", "451 files already formatted", "Success: no issues found in 167 source files", "Contracts: 5 kept, 0 broken.", "2164 passed, 4 xfailed in 94.87s".
Plan (P0, in order): 02 calculators (Mon), 03 Cash-Flow agent (Tue, PR for the Wed sync), 04 recon core (Wed), 05 party matching and round-trip (Thu), 06 cycle search (Thu to Fri), 07 Fraud agent (Mon 14, G2b).
Estimate [ESTIMATE]: 02 0.75 to 1.0, 03 1.0 to 1.25, 04 1.0 to 1.25, 05 0.75, 06 1.0. Total about 4.5 to 5.25 days against 4.75 committed and 5 available. Fits only with no slip; the 8.6 rule applies (cycle search moves to the tail if 03 is not merged at Wed 18:00).
Ready-by for others: real Cash-Flow metrics PR Tue 8 Dec (Rishith, Saket); R-SK-02 metric names to Saket and R-RS-02 severity proposal to Rishith by Wed 9 Dec; 2593 bp HIGH answer (P14) with W2-SW-04 Wed 9 Dec; real Fraud agent with REQUEST_RECHECK for Nikhil's loop Mon 14 Dec.
In progress: W2-SW-02.
Blocked: none. Fallbacks in use: canonical fixtures (Hansika's parsers), hand-built GST fixture for scenario B (W3-NK-03), fake for SUPERSEDED (W2-NK-02), scan-signal fixtures (R-SW-02).
Next: W2-SW-02, then W2-SW-03.
Requests: R-SW-03 (xfail flip order), R-SW-04 (re-check message path), both to Nikhil.
Risks: (1) the four xfails need Fraud's ratio, not only Cash-Flow (R-SW-03), so the G2a line "four xfailed tests passing" depends on W2-SW-04; (2) `Metric` has no params or excluded-ids field and no `RECHECK_BAD_EVIDENCE` reason, so the design note's excluded-credit reasons, `gap_months` and `balance_source` cannot be stored; I keep to the frozen shape and list the loss in STATUS (no CCR yet); (3) no slack: 4.75 committed days against about 5.
Not verified: scenario runs with real agents (no real agent yet); hold-out seeds not touched.

### Sathwik, Sun 6 Dec 2026 21:47 IST (end of session)
Done: W2-SW-01 (branch `docs/sathwik-week2-ack`), W2-SW-02 (`feat/sathwik-cashflow-calculators`), W2-SW-03 (`feat/sathwik-cashflow-agent`); all three committed locally and stacked in that order, NOT pushed yet (no GitHub credentials in this session), so no PR numbers yet; status IN_REVIEW once pushed.
Evidence: `make check` on `feat/sathwik-cashflow-agent`: "All checks passed!", "456 files already formatted", "Success: no issues found in 169 source files", "Contracts: 5 kept, 0 broken.", "2220 passed, 4 xfailed in 80.71s". Full `pytest -q`: 2220 passed, 4 xfailed. `kernel/finance` and `agents/cash_flow`: 100 % line and branch. Dry run (`spikes/sathwik/dryrun/compare.py` on regenerated seed-1 cases): 76 rows, 0 mismatches. Scenarios A, B, B-single, C through the real graph and store: all reach AWAITING_APPROVAL; Cash-Flow writes 71 metrics on A and C and 26 on B and B-single, with values equal to the dry run's hand values.
In progress: none.
Blocked: none. The four T-A69-01 xfails stay: each scenario fails only on Fraud's `BANK_TO_GST_RATIO` (R-SW-03).
Next: W2-SW-04 (`kernel/recon` core, Wed 9 Dec), then W2-SW-05.
Requests: R-SW-03, R-SW-04, R-SW-05 (all to Nikhil, open).
Risks: (1) the G2a line "four xfailed tests passing" depends on W2-SW-04 writing the ratio (R-SW-03); (2) `TOTAL_INFLOW_ADJ` cannot run in the graph until R-SW-04 is answered; (3) scenario A's `DSCR` cites 3 of its 4 inputs until R-SW-05 lands.
Not verified: the `BALANCE_BREAK` link on real Intake output (Hansika's agent is a stub; tested with injected finding ids); a PR review by anyone.

### Sathwik, Sun 6 Dec 2026 22:40 IST (answers to Nikhil's two points)
Done: (1) Fraud ratio question answered below and written into `recon_design.md` (section 8.1, "Output") as an invariant; (2) W2-SW-12 added to my rows as BLOCKED on R-SW-06. Branch `docs/sathwik-fraud-ratio-and-sw12` (stacked on `feat/sathwik-cashflow-agent`).
(1) Does the real Fraud agent always write its RANGE `BANK_TO_GST_RATIO`, even INCONCLUSIVE? **Today no**: the Fraud agent is still a stub and writes nothing. **From W2-SW-04 on, yes, with two exceptions.** Every completed run writes exactly one, in any status (no GST gives INCONCLUSIVE `INSUFFICIENT_PERIOD`, as scenario B will), and it is written **last** in the batch, so it never exists after a half-written run. The two exceptions: a FAILED run writes nothing (the case goes to `AGENT_FAILED`, never to the screen), and a case with no applicant bank statement writes no ratio (no window to give it a period; the run is `inconclusive` with `missing = BANK_STATEMENT`). Also: in a re-check loop the ratio exists after round 1 while round 2 may still be pending. Advice to Rishith: "ratio exists" is safe as "Fraud completed at least once"; for "Fraud is done" read the case state (AWAITING_APPROVAL) as well. Tests named in W2-SW-04 and W2-SW-07.
(2) W2-SW-12: accepted as work, not started, BLOCKED on R-SW-06 (generator ownership in writing; GSTIN state-code decision). Capacity: P0 rows 02 and 03 are done ahead of plan (about 1.75 days), so 1.0 day fits by Fri if 04 to 06 hold their estimates [ESTIMATE].
Evidence: docs only; no code changed since the 21:47 block (`make check` 2220 passed, 4 xfailed).
Next: W2-SW-04 on Mon 7 Dec, then W2-SW-05.
Requests: R-SW-03, R-SW-04, R-SW-05, R-SW-06 (all to Nikhil, open).
Risks: (1) if R-SW-06 is not answered by Wed, W2-SW-12 returns to Nikhil by the rule he set; (2) a real GSTIN state code moves synthetic data closer to a real identifier.
Not verified: whether a case with no applicant statement can reach the decision screen; whether changing the GSTIN literal changes any golden value (the doc hash does not depend on it: `doc_sha256(scenario, seed, doc_id)` [ASSUMPTION from reading `documents.py`, not run]).
