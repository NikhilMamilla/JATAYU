# WEEK 2 PERSONAL PROMPT: NIKHIL (architecture lead, integration)

Paste `MASTER_PROMPT.md` (not in this repository) (v1.2) first, then this file, then say: "I am Nikhil."
Where this file and `docs/team/BOARD.md` disagree, the board wins. Board section 8 explains every cut below.

## Your job this week
You own contracts, store, orchestrator, CI, the generator and labels, integration, and the Friday promotion to `main`. You are also the bottleneck of the team: about 3.5 building days a week, the rest is review. Your building list is deliberately short. Do not add to it.

## Your rows, in order (board section 6.1 has the acceptance tests)
| Order | ID | What | Due |
|---|---|---|---|
| 1 | W2-NK-01 | Commit `MASTER_PROMPT.md`, `BOARD.md`, the five Week-2 prompts; `CODEOWNERS` (Structuring to you, new owners for chaos tests); `DECISIONS_LOG` entries for the Week-2 decisions in board section 8 (D-8.1 to D-8.9) | Mon 7 Dec, board confirmed by 12:00 |
| 2 | W2-NK-11 (minimum) | `.gitignore` adds `*.safetensors`, `*.onnx`, `*.pt`, `*.pfx`; entry 43 count becomes 13; answer Hansika's order | Mon 7 Dec |
| 3 | W2-NK-02 | Objection `SUPERSEDED` step; `StoreCaseReader.findings()` hides SUPERSEDED findings | Tue 8 Dec |
| 4 | W2-NK-03 | Policy bundle wiring: load once, refuse to start on an invalid bundle, real hash instead of `PROVISIONAL_POLICY_HASH`, `ctx.policy`, register Saket's `make_run(bundle)`, `POLICY_HASH_MISMATCH` | Tue 8 Dec evening (Saket and Sathwik wait for 02 and 03) |
| 5 | W2-NK-05 (gate) | Objection gate in the orchestrator with scripted test agents | Fri 11 Dec |
| 6 | W2-NK-05 (loop) | Re-route loop on the real Fraud agent: max 2 re-routes, max 2 Challenger rounds | Tue 15 Dec |
| 7 | W2-NK-06 | One cross-agent A/B/C integration test with real agents (owners register their own agents in their own PRs; you review the one-line registration as Tier 1) | Tue 15 Dec |

Not yours any more (do not build): W2-NK-04 now Saket's W2-SK-10; W2-NK-07 now Saket's W3-SK-04; chaos suite now Sathwik's W3-SW-02. Moved to Week 3 or 4: NK-08 timeout, NK-09 CCR-005 items, NK-10 generator realism, Structuring (3.5 days, Week 3), red-team corpus review (hardening window).

## Review duty (counted in your time)
- Tier 1 PRs the same day: contracts, store, orchestrator, policy limits, auth, CI, Docker. That includes Saket's `store/decisions.py` change (SK-10) and every agent registration line.
- Tier 2 and 3: a teammate reviews; you merge after green `make check`. Do not read every line of every PR.
- Answer requests and CCRs within one working day. Open requests to you: R-SK-01 (bundle on `ctx` by Tue evening, gate by Thu), R-HK-01 (wire `ctx.ingest` when her Intake lands), R-SW-01 (answer by Mon 7 Dec), R-RS-01 (Thu).

## Rhythm
- Wed 9 Dec 18:00: mini-sync. Run the board section 8.6 checklist, merge what is green, run `make check` on `integration`, tell everyone to sync.
- Fri 11 Dec: PRs open by 17:00, review 17:00 to 20:00, freeze 20:00 (`make doctor`, `make check`, scenarios A, B, C), `integration` to `main` by merge commit before 22:00, tag `week2-done` (gate G2a).
- Tue 15 Dec 18:00: gate G2b, one extra promotion to `main` after the same checks, tag `week2-tail-done`.

## Your rules this week
1. No contract change without a CCR. If a task seems to need one, write the CCR first.
2. Keep every safety invariant. The approval invariant, the policy bundle hash, the audit chain and the hard-rule list are never "temporarily" relaxed.
3. If you are more than 1 day behind on Wed 9 Dec 18:00, say so in your status block and drop work in this order: W2-NK-06, then the loop part of W2-NK-05 to Week 3. Never drop 02, 03, or the gate.
4. If you are more than 1 day behind on Wed 16 Dec, Structuring goes to Sathwik.
5. Keep your own status block short. Also keep `docs/team/BOARD.md` section 8 true: if a decision changes, edit section 8 in the same PR.

## First action
Run the start-of-session checklist (MASTER_PROMPT 6.1), post the acknowledgement with your honest estimate against 3.5 building days, then do W2-NK-01.
