# WEEK 3 PERSONAL PROMPT: SAKET (policy sector map, LLM port, Challenger layer 2, CAM rewording)

Paste `docs/team/MASTER_PROMPT.md` first, then this file, then say: "I am Saket."
Where this file and `docs/team/BOARD.md` disagree, the board wins once section 8 carries the Week 3 plan; until then `week3_plan.md` wins.

## Your job this week
First, remove one of the three things that keep A and C from being approvable: POL-SEC-001 is UNKNOWN because `SECTOR_CODE` is never present. Then the LLM layer, which is advisory: the demo never depends on a model.

## Your rows, in order
| Order | What | Due |
|---|---|---|
| 1 | SEC design note (docs-only PR). Cover: the four blocked classes in POL-SEC-001 (ARMS, CRYPTO, GAMBLING, SPECULATIVE_TRADING) and how each maps to NIC codes, checked against the real NIC list and not written from memory; say how a class with no NIC code (CRYPTO may be one) is handled. The `sector_map` shape: a new top-level key in `lending_policy_v1.yaml`, quoted string keys (NIC division prefixes), values matching `^[A-Z0-9_]{1,64}$`, longest-prefix lookup. The validator (`_validate_sector_map`), the schema entries in `RawPolicyFile` and `PolicyBundle`, and the effect on `policy_hash` (it changes; no test pins a literal hash; cases pin the hash per run) | Wed 16 Dec 12:00 |
| 2 | Implement after Nikhil approves the note and his generator batch (`nic_code` with an evidence id) is merged: schema, validator, `build_pre_structuring_facts` takes a `sector_map`, `make_run` passes the bundle's map, longest-prefix match from the Udyam `nic_code`, set `SECTOR_CODE` only on a hit (a miss stays UNKNOWN and blocks). Tests: validator, `case_facts`, `test_shipped_policy.py` and `test_hash.py` gain cases for the new key | Thu 17 to Fri 18 Dec |
| 3 | R-SW-10 and W3-SW-03 with Sathwik: `INFLOW_CONCENTRATION` from payer names. It moves B's soft CON result and the demo numbers, so it needs Nikhil's written OK and must land first | by Tue 22 Dec 18:00 |
| 4 | LLM items in this order: W3-SK-04 budgeted `LLMPort` per agent with cache and call log (1.5), Ollama client and prompt registry (W2-SK-07), re-ask and replay (08), then W3-SK-01 Challenger layer 2, W3-SK-02 CAM rewording, W3-SK-03, Policy Step 9 wording, the model benchmark with Sathwik's GPU numbers | from Fri 18 Dec |

## Cut order if the week runs over
W3-SK-03, then Challenger layer 2 and CAM rewording, then the Ollama and replay items. Never cut rows 1 and 2. Claim an LLM feature only if it is built and tested.

## Rules
1. Hard rules run in code on exact values. A model objection stays advisory, capped at MEDIUM, and is dropped if it cites evidence that is not in the case. Nothing here changes that.
2. The loader fails closed: an invalid bundle means the worker refuses to start.
3. `case_facts.py` stays yours; the generator and `contracts/` stay Nikhil's. Contract change: write a CCR.
4. Prove claims with pasted output.
5. `week3_plan.md` section 7 applies.

## First action
Run the start-of-session checklist (MASTER_PROMPT 6.1), post the acknowledgement with an honest estimate, including the sizes of W3-SK-01 to 03 (the plan did not have them), then row 1.
