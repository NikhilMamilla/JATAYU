"""Agent 7: Challenger (STUB, marker only).

Owner: Saket
Allowed imports: contracts, kernel, ports
Status: STUB (3 Dec 2026). This module has NO `run()` on purpose. `tests/orchestrator/test_registry.py`
(Nikhil's file) asserts that the Challenger has no `run` and falls back to the orchestrator stub;
adding a `run` here would fail that test. The ready-to-add function is described in
`docs/architecture/llm/REQUESTS_TO_NIKHIL.md` (item 8): once Nikhil points that test at another agent,
`run` is added here (inconclusive, `missing` = AGENT_STUB, nothing fabricated, `ctx.llm` unused).
The objection and message builders already exist in `contract_adapter.py`.
"""

IS_STUB = True
