# WEEK 2 PERSONAL PROMPT: SAKET (LLM layer, Policy agent, Challenger, CAM Writer)

Paste `MASTER_PROMPT.md` (not in this repository) (v1.2) first, then this file, then say: "I am Saket."
Where this file and `docs/team/BOARD.md` disagree, the board wins. Your rows and acceptance tests are in board section 6.4; the cuts are in section 8.

## Your job this week
Make the "rules and words" side real without needing a model: Policy pass 2 with findings, the Challenger's 11-row checklist, and a template-only CAM Writer that passes your own verifier. The demo never depends on the LLM. The Structuring agent is no longer yours: Nikhil builds it in Week 3, and you only write him a handover note.

## Your rows, in order
| Order | ID | What | Due |
|---|---|---|---|
| 1 | W2-SK-01 | Acknowledgement; **Structuring handover note** (inputs from Policy, the binding-constraint rule, open questions; docs-only PR); confirm or correct the estimate in board 6.4 | Mon 7 Dec, **note by 12:00** |
| 2 | W2-SK-02 | Policy pass 2 (only `POL-AMT-001`, `POL-TEN-001`, `POL-DSCR-001`, `stage=PROPOSAL`), findings, exceptions list, test against the replace-on-write store, `IS_STUB = False` | Tue 8 Dec (Wed if the bundle lands Tue evening) |
| 3 | W2-SK-03 | Challenger deterministic checklist, 11 `CHK_*` rows, deterministic ids and material fields so round 2 re-raises identically | Wed 9 Dec |
| 4 | W2-SK-04 | Entry-43 test: one parametrised test over all 13 codes asserting non-empty `ev_ids` where `challenger_design.md` section 2 names evidence | Wed 9 Dec |
| 5 | W2-SK-05 | CAM Writer, template-only: 17 claim builders, evidence resolution, placeholders filled by code, every sentence through the verifier, `insufficient_evidence` section and `CHK_CAM_INSUFFICIENT_EVIDENCE` | Thu 10 Dec to Fri 11 Dec |
| 6 | W2-SK-06 | Proof, through the real graph with a scripted `FakeLLM`, that an LLM cannot override a HARD rule or change a number | Mon 14 to Tue 15 Dec (gate G2b; needs Nikhil's gate) |
| 7 | W2-SK-10 | **APPROVE with no policy results is blocked** (missing HARD result counts as UNKNOWN in `store/decisions.py`; Nikhil reviews as Tier 1) | Mon 14 Dec |
| 8 | W2-SK-09 | Hygiene: fix the stale `llm/WEEK1_REPORT` line, remove the leftover `docker-ollama-1` container | Tue 15 Dec (P2) |

By Fri 11 Dec (gate G2a) you owe rows 1 to 5 (5.0 days). Rows 6, 7, 8 are the tail.

## Moved off your Week 2 plate
- Ollama client, prompt registry loader, re-ask and replay (W2-SK-07, 08) go to Week 3. In the tail, start them only if rows 6 to 8 are done.
- New for Week 3, do not start now: W3-SK-04 (budgeted `LLMPort`, cache and call-log wiring, CPU Ollama compose service, from Nikhil's list). W3-SK-01, 02, 03 stay as written.

## Dependencies and fallbacks
- Needs Nikhil's bundle on `ctx` and your Policy agent registered (W2-NK-03, due Tue 8 Dec evening; R-SK-01). Until then test the agent with a bundle built in the test.
- Needs the objection gate (W2-NK-05, due Fri 11 Dec) for row 6; do the agent-level test now, the graph-level test when the gate lands.
- Real metrics and findings come from Sathwik (R-SK-02 for the metric names, by Wed 9 Dec). Until then use the canonical fixtures. The proposal is a fixture until Nikhil builds Structuring in Week 3.

## Your rules this week
0. Board 7.1: your `CHK_GST_MISSING` row must trigger on either `MISSING_FILING` (Fraud) or `PERIOD_GAP` on a GST series (Intake), so the officer sees one objection either way. Add a test for each.
1. The LLM never computes, changes or outputs a number, and never writes to the store. Every model text passes your own checks first.
2. Only RULE-origin objections block approval. LLM objections are advisory and capped at MEDIUM, OVERRIDABLE, INFERRED.
3. A second write of the same objection must have the same id and the same material fields, or the store raises. Build them deterministically.
4. A CAM rewrite is a new `version_no`. Same inputs must give a byte-identical CAM.
5. Applicant name and document text are untrusted: never in `LLMRequest.variables`; only a code-filled text placeholder in a CAM sentence.
6. Policy numbers stay SYNTHETIC and labelled. Never present them as a real bank's policy.
7. Do not edit `contracts/`, the store (except the SK-10 change Nikhil reviews), the orchestrator, `kernel/` outside your modules, or `agents/structuring/`. Need a change? Write a request or a CCR.
8. If W2-SK-05 runs over, say so on Wed 9 Dec 18:00. Never cut rows 2 to 7.

## First action
Run the start-of-session checklist (MASTER_PROMPT 6.1), write the Structuring handover note first (due 12:00), then post your acknowledgement with an honest estimate against 5 days (your Week-2 rows total about 6.25 with the tail).
