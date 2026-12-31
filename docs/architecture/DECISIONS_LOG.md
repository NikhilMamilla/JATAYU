# Decisions Log

New decisions made during Week 1 that are not already covered by D1–D17 in the approved
architecture. Approved-decision changes are stop-and-ask; this log is for additions within
already-delegated authority (`WEEK01_PLAN.md` §8).

## 2026-12-01 — W1-04 contracts v0.1

1. **`MetricStatus` has a single definition, in `contracts/enums.py`.** The master prompt
   (`NIKHIL_WEEK01_MASTER.md` 7.2) mentions it both in `enums.py` (#3) and `money.py` (#2);
   `enums.py` wins. `money.py` does not define or re-export it. (Nikhil's explicit instruction.)

2. **`CaseId`/`DocId`/`RunId`/`JobId` format: standard UUID4 string, lowercase.** Neither the
   architecture doc nor the master prompt specifies an exact format for these four — only
   "strings with regex validation" — unlike `EvidenceId`, which is exact and architecture-mandated.
   UUID was chosen as the simplest standard option requiring no new registry or sequence
   generator. This is a v0.1 proposal, not an architecture decision; revisit if a human-readable
   or prefixed form is wanted before v1.0 freeze.
   **Superseded 2026-12-02 — see entry 27.**

3. **`errors.py`'s `ERROR_CATALOGUE` is populated only with the four `E-DEC-*` codes the master
   prompt actually names** (stale approval, open critical objection, role not allowed, duplicate
   idempotency key). The other prefixes it lists (`E-UPL-*`, `E-PRS-*`, `E-ORC-*`, `E-STO-*`,
   `E-LLM-*`, `E-POL-*`) are reserved namespaces with no concrete first member specified anywhere;
   this was not invented. Add codes under those prefixes, with their owning task, as each area is
   built (ingestion, orchestrator, store, LLM, policy).

4. **`codes.py`'s `CLAIM_CODES` and `RULE_CODES` registries are empty; `OBJECTION_CODES` has only
   `AGENT_FAILED`.** No starter list for claim or policy-rule codes exists anywhere in the
   architecture or master prompt, and `AGENT_FAILED` is the only objection code the master names
   explicitly (as the one "structural" code allowed without `ev_ids`). `validate_code` therefore
   returns `False` for every other claim/rule/objection code until the owning teammate (Saket)
   submits a CCR — fail-closed by design.

5. **`parsed.py` fields are PROVISIONAL pending Hansika's CCR-001.** CCR-001 had not been
   submitted (`docs/contracts/requests/` is empty) as of drafting. Per Nikhil's explicit
   instruction, v0.1 does not wait for it: `parsed.py` is implemented from the master spec as
   given, with every model's docstring marked "PROVISIONAL until CCR-001 and Hansika's parsers
   are reviewed." Expect field changes in W1-05 once CCR-001 arrives.

6. **`transactions.py`'s `Transaction` implements the master spec verbatim, not CCR-003's richer
   proposal.** Compared field-by-field against `kernel/finance/_temp_types.BankTxn`/
   `StatementMeta` and CCR-003 item 3.1 (Sathwik's), per Nikhil's explicit instruction. CCR-003
   proposes a materially different shape: `amount_paise` + `direction` (CR/DR) instead of the
   master's `debit_paise`/`credit_paise` split; `statement_id`/`account_holder_key`/
   `account_no_hash` instead of `case_id`/`doc_id` directly on the row; `seq` (intra-day order),
   `value_date`, raw `narration` alongside `narration_norm`, `counterparty_raw`, and
   `instrument_ref`, none of which exist in the master's `Transaction`; a 10-value `channel`
   literal (adds `ECS_NACH`, `CARD`, `INTERNAL`) vs. the master's 7-value enum; and no `txn_id`
   field at all (CCR-003 identifies rows by `ev_id` + `seq`). CCR-003's own §15 ("Nikhil's
   decision") is still marked "_Pending._" for every item, so none of this is pre-applied.
   `TxnId` was added to `ids.py` (not in the master's explicit ids.py list, #1) because
   `Transaction` needs it and nothing else defines it; given the same UUID treatment as
   `CaseId`/`DocId`/`RunId`/`JobId`.

7. **`agent_io.py`/`ports.py` are only partially implemented in this layer — a real sequencing
   conflict, flagged rather than silently resolved.** The approved build order is "leaf files,
   then evidence/documents/transactions, then agent_io/ports, then the rest" — placing agent_io/
   ports *before* `metrics.py`, `findings.py`, `objections.py`, `messages.py`, `policy.py`.
   But architecture.md 5.8's `AgentOutput` needs `findings[]: Finding`, `metrics[]: Metric`,
   `objections[]: Objection`, `messages[]: AgentMessage`, and `ports.py`'s `CaseReader`/
   `AgentWriter`/`PolicyEnginePort`/`FormulaPort` need those same types in their method
   signatures — none of which exist yet in this order. Implemented now, with no forward
   dependency: `agent_io.py`'s `Budget`, `AgentError`, `LLMCallRecord`, `AgentInput`; `ports.py`'s
   `Clock` and `EvidenceResolver` (the latter needs only `Evidence`, already built). Deferred:
   `AgentOutput`, `AgentContext`, `CaseReader`, `AgentWriter`, `LLMPort`, `PolicyEnginePort`,
   `FormulaPort`, `AgentFn` — these need "the rest" to exist first, or the approved order needs
   Nikhil's explicit override.

8. **`max_wall_s` on `Budget` is `int` seconds, not `float`.** `test_no_float.py` forbids
   `float` anywhere in `contracts/`/`kernel/`, not only in explicitly-money-named fields
   (architecture.md 5.6's rule is blanket, matching existing config convention, e.g.
   `config/app.yaml`'s `*_timeout_s: int` keys).

9. **`LLMCallRecord`'s field list is a minimal, PROVISIONAL best effort.** No field list for it
   is given anywhere beyond the type's name (master.md 7.2 #12). Fields chosen from the project's
   own stated goals only (pinned model digest for deterministic replay, token/duration
   accounting): `prompt_id`, `model_digest`, `tokens_in`, `tokens_out`, `duration_ms`.

## 2026-12-01 — W1-04 build-order correction (Nikhil's decision)

10. **The agent_io/ports sequencing conflict (entry 7) is resolved by reordering, not by
    stubbing.** New order for the remainder of v0.1: (1) `metrics.py`, `findings.py`,
    `objections.py`, `messages.py`, `policy.py` — these depend only on `ids`/`enums`/`money`/
    `evidence`/`codes`, already built; (2) finish `agent_io.py`/`ports.py` completely
    (`AgentOutput`, `AgentContext`, and every Protocol); (3) `proposal.py`, `cam.py`,
    `decision.py`, `audit.py`, `state.py`. No placeholder types were used at any point.

11. **`Finding.status` reuses `ObjectionStatus` (OPEN/CLEARED/SUPERSEDED).** The master lists a
    `status` field on `Finding` (7.2 #9) but names no dedicated enum for it; a finding can be
    superseded by a re-run the same way an objection can, so the existing enum was reused rather
    than inventing a new one with no specified values.

12. **Registry enforcement is asymmetric by design, not an oversight.** `Metric.code` and
    `Finding.code` are validated against `METRIC_CODES`/`FINDING_CODES` (non-empty starter
    lists, architecture.md 7.1: "codes are validated against a registry module"). `Objection.code`
    and `PolicyRule.rule_id` are NOT validated the same way: `OBJECTION_CODES` has only one
    structural entry and `RULE_CODES` is empty, so the same enforcement would reject every real
    objection/rule until Saket's CCR. `OBJECTION_CODES` is instead used only inside `Objection`'s
    own validator, to decide the `ev_ids` exemption — its intended use per `codes.py`'s own
    docstring.

13. **`Objection.answered_by` is a plain `str`, not `Role`.** The master names no type for this
    field; `Role` is a vocabulary of roles (officer/analyst/admin), not an individual's identity,
    so it would not actually identify who answered.

14. **`Metric.period` is a plain `str` label** (e.g. `"2026-11"`, `"FY2026-27"`), not CCR-003
    item 7's richer `Period` type (kind/start/end/label) — that CCR is not pre-applied. Revisit
    once a `Period` contract is actually decided.

## 2026-12-01 — W1-04 agent_io/ports completed

15. **A second, narrower sequencing conflict found and resolved: `CaseReader.proposals()`.**
    `LoanProposal` (proposal.py) does not exist yet — it is step 3, after agent_io/ports in the
    reordered build. Every other read `CaseReader` names (`documents`, `transactions`, every
    `parsed.py` type, `metrics`, `findings`, `objections`) is implemented. `proposals()` is
    deferred, to be added once `proposal.py` exists, rather than invented with a placeholder
    return type.

16. **The `AgentContext`/`AgentFn` circular import is broken one-directionally, not with mutual
    `TYPE_CHECKING` guards.** `agent_io.py`'s `AgentContext` needs `ports.py`'s Protocols
    (`CaseReader`, `AgentWriter`, `Clock`, `LLMPort`, `EvidenceResolver`, `FormulaPort`,
    `PolicyEnginePort`) only as type annotations — never introspected at runtime (it is a plain
    `dataclass`, not a pydantic model) — so `agent_io.py` imports them under `TYPE_CHECKING`
    only. `ports.py`'s `AgentFn` genuinely needs `agent_io.AgentContext`/`AgentInput`/
    `AgentOutput` as a real `Callable[...]` alias, so `ports.py` imports `agent_io` directly.
    One real edge, one type-only edge: no cycle, confirmed by `mypy --strict` (78 files) and
    `lint-imports`.

17. **`AgentContext` is a stdlib `dataclass`, not a pydantic `BaseModel`.** It aggregates
    `Protocol` instances, which are structural/behavioural, not data to validate or serialise —
    the same pattern `kernel/finance/_temp_types.py` uses for its own aggregate types.
    "pydantic and the standard library only" permits this.

18. **`LLMResult`'s field list is a minimal, PROVISIONAL best effort** (`text`, `call:
    LLMCallRecord`), same reasoning as `LLMCallRecord` itself (entry 9): no field list is given
    anywhere beyond the method's name and return type.

19. **Every other `ports.py` method signature not given verbatim by the master (all of
    `CaseReader`, `AgentWriter`, `PolicyEnginePort.evaluate`'s `facts` type,
    `FormulaPort.compute`'s `inputs` type) is this module's own minimal design**, not an
    architecture mandate, chosen to match the master's prose description with no more surface
    area than the four record types (`Finding`/`Metric`/`Objection`/`AgentMessage`) and the
    parsed-document types actually support today.

## 2026-12-01 — W1-04 proposal, cam, decision, audit, state (step 3)

20. **`LoanProposal.binding_constraint` is `Literal["REQUESTED", "POLICY_CAP",
    "DSCR_CAPACITY"]`.** Not invented: architecture.md §7 names exactly these three
    (Structuring: "amount = min(requested, cap, DSCR capacity)"). `ProposalScenario` has no
    field list anywhere beyond "scenarios (max 3)"; it mirrors `LoanProposal`'s own comparable
    numeric fields (minus `proposal_id`/`scenarios`/`proposal_hash`, to avoid recursion) —
    PROVISIONAL, like `LLMCallRecord`/`LLMResult`.

21. **`compute_proposal_hash`/`compute_cam_hash` share one scheme**: sorted-key canonical JSON
    (`json.dumps(..., sort_keys=True, separators=(",", ":"), ensure_ascii=True)`), sha256 hex,
    excluding the hash field itself regardless of its current value (so the same function both
    computes and verifies). Tested for determinism, order-independence, and change-sensitivity.

22. **`compute_audit_hash`'s algorithm is fully specified and frozen by a golden test**, as the
    master requires: `sha256(utf8((prev_hash or "") + canonical_json(event_fields)))`.
    `event_fields` must already be JSON-primitive (`str | int | bool | None`); this function does
    not serialise `datetime` itself — callers pass `at` as an ISO-8601 string. Golden hex values
    are in `tests/contracts/test_audit.py`, computed once in this session and hard-coded; any
    future change to the algorithm, field order, or separators will break that test by design.

23. **`Decision` enforces only the self-contained half of its master-stated rule.**
    `reason_text` is required for REJECT/SEND_BACK (enforced here). "APPROVE with any cleared
    OVERRIDABLE objection also requires `reason_text`" is NOT enforced here: `Decision` carries
    no objections list, so this model cannot know whether one was cleared. This must be enforced
    by the writer/store layer (W1-07) using the case's actual objections — not invented as an
    extra field on `Decision` itself.

24. **`Claim.confidence` reuses `Evidence.confidence_pct`'s 0..100 integer-percent convention.**
    No type is given for "confidence" anywhere; this keeps one convention for "how sure" across
    the two places it appears, rather than inventing a second one (e.g. a `Decimal` 0..1 ratio).

25. **`CaseState.policy_hash` is required (not `Optional`), matching the master's literal field
    list** (no `?` on it, unlike `reversal_of?` elsewhere), even though in practice an
    early-run state (before the Policy node executes) will not yet have a policy hash. Flagged
    as friction for W1-09 (orchestrator), not silently resolved by making the field optional
    without being asked to.

26. **22 of 22 `src/saakshya/contracts/` files from NIKHIL_WEEK01_MASTER.md 7.2 now exist.**
    `__init__.py`'s `CONTRACT_VERSION` stays `"0.1.0"`; no v1.0 freeze was performed.

## 2026-12-02 — W1-04 entity ids made readable (supersedes entry 2)

27. **`CaseId`/`DocId`/`RunId`/`JobId`/`TxnId`/`MetricId`/`FindingId`/`ObjectionId`/`MsgId`/
    `ProposalId`/`ClaimId`/`SentenceId`/`CamId`/`DecisionId` now share one readable, path-safe
    pattern (`^[A-Za-z0-9][A-Za-z0-9._-]{2,63}$`) instead of the UUID4 pattern from entry 2.**
    Demo cases and fixtures need readable, deterministic ids (`CASE-A001`), and the API and UI
    already use ids in that form — the UUID choice did not match what the rest of the system
    was already doing. UUID strings still match the new pattern, so no existing valid id breaks.
    `EvidenceId` is unaffected (architecture-mandated, exact format).

## 2026-12-02 — W1-05 contracts v0.2

28. **Contracts v0.2 lands, implementing CCR-003/CCR-004 and their amendments in full**
    (`docs/contracts/decisions/CCR-003-004-decisions.md` sections A-E). `CONTRACT_VERSION =
    "0.2.0"`. No v1.0 freeze was performed. See `docs/contracts/CHANGELOG.md` for the full list
    of added/changed/removed types and fields, and the exact v0.1 names that no longer exist
    (`TxnId`, `ErrorCode`, `ErrorMeta`) — each member's gap list should be checked against that
    changelog, not against this log entry.

## 2026-12-02 — W1-07 contracts v0.2.1 (two gaps closed while building the store writer)

29. **`Objection.raised_by: AgentName` added, required.** Building `store.agent_writer.
    StoreAgentWriter` against v0.2 surfaced that `Objection` is the only `AgentWriter`-written
    record with no producer-agent field at all (`owner_agent` names who must act on it, not who
    raised it) — `write_finding`/`write_metric`/`write_message` could each enforce "writer's
    bound agent matches the record's own producer field", `write_objection` could not. Not
    invented silently: flagged as a gap in the prior session's `agent_writer.py` module
    docstring, closed here on explicit instruction. Every existing `Objection(...)` construction
    in `tests/contracts/test_review.py`, `tests/store/test_lifecycle.py`, and
    `tests/contracts/test_objections.py`'s own helper was updated to supply it.

30. **`AgentWriter.write_policy_results`/`write_proposal`/`write_cam_version` added.** The v0.2
    `AgentWriter` protocol (5 methods) had no write path for `PolicyResult`, `LoanProposal`, or
    `CamVersion` at all — `store/repos/{policy_results,proposals,cam_versions}.py` (prior
    session) existed only as read paths for `get_review_packet`, with an explicit note that no
    writer covered them. Closed here on explicit instruction, with a binding rule enforced by
    `StoreAgentWriter` itself (none of the three types carries a producer-agent field to check
    automatically, unlike `Finding`/`Metric`): `write_policy_results` only from `POLICY`,
    `write_proposal` only from `STRUCTURING`, `write_cam_version` only from `CAM_WRITER`.

31. **`ids.RunId`'s docstring corrected, no type change.** It named "orchestrator" as the
    producer; the orchestrator does not exist yet, and `store.lifecycle.start_run` is what
    actually generates a run id today. Documentation-only.

32. **`CONTRACT_VERSION = "0.2.1"`.** No v1.0 freeze performed. See
    `docs/contracts/CHANGELOG.md` for the full entry.

## 2026-12-02 — W1-07 contracts v0.2.2 (job-sweep audit, and splitting E-DEC-002)

33. **`sweep_abandoned` now audits every job it touches.** `store.jobs.sweep_abandoned` silently
    requeued or abandoned stale `RUNNING` jobs with no audit trail at all — the only state
    change in the store that bypassed the audit log. Closed by adding
    `AuditAction.JOB_REQUEUED`/`JOB_ABANDONED` (`actor_kind=SYSTEM`) and writing one such event
    per touched job inside the same transaction as its status change. The sweep has no
    caller-supplied `request_id` (it is not an API request); `request_id` is synthesised per job
    as `f"sweep-{job_id}"` rather than left blank, since `AuditEvent.request_id` is non-empty by
    contract.

34. **`E-DEC-002` split from a failing/unknown HARD policy result, which gets its own code
    `E-DEC-006`.** `store/decisions.py`'s v0.2.1 docstring flagged this as a gap: one code was
    standing in for two distinguishable refusal reasons ("an open objection" vs "a HARD policy
    result failed or is unknown"), which a client cannot tell apart from the error code alone.
    `E-DEC-002` now means an OPEN objection only.

35. **APPROVE-with-cleared-OVERRIDABLE-and-no-`reason_text` gets its own code, `E-DEC-007`, and
    is now audited.** Entry 23 established this half of the master's rule is store's job, not
    the contract's, because `Decision` cannot see the case's objections; v0.2.1 enforced it but
    raised with no catalogue code and no audit event at all — the one refusal in
    `finalize_decision` that left no record. Closed by giving it `E-DEC-007` and routing it
    through the same `refusal_code`/`DECISION_REFUSED` path every other refusal already uses.

36. **`CONTRACT_VERSION = "0.2.2"`.** No v1.0 freeze performed. See
    `docs/contracts/CHANGELOG.md` for the full entry.

## 2026-12-02 — D9 finalized: KEEP LangGraph

37. **D9 (orchestration engine) is finalized as KEEP LangGraph, per ADR 0003.** The Week-1 spike
    (Spike L, W1-03, and its Spike L11 follow-up on upstream issue #8039) found LangGraph durable
    enough to keep, subject to four mandatory conditions carried forward into the W1-09
    orchestrator build:
    1. Checkpoint durability is `"sync"` for the worker.
    2. Writes are idempotent, enforced at the persistence/store boundary — a replayed node must
       never create a duplicate business record; idempotency is keyed on a stable identifier at
       the store write itself, never assumed from checkpoint state.
    3. Timeouts are ours, not the framework's: per-node `timeout=` bounds async nodes only; sync
       work goes through `run_with_budget`.
    4. One active job per `(case_id, run_no)` is enforced by the store (the job table's partial
       unique index) — mandatory, not optional.
    `docs/architecture/saakshya_architecture.md`'s D9 entry is updated to match. ADR 0003's status
    moves from "proposed" to finalized by this entry.

    **Amendment, 2026-12-03 (approval-invariant hole fix block):** condition 3 is **not**
    enforced in the skeleton. `budget.run_with_budget` exists and is unit-tested on its own, but
    is not wired into `guarded.call_agent` — every agent reads through the run's one shared
    `sqlite3.Connection`, which cannot cross threads (`store/db.py`), so running an agent on a
    second thread to enforce a real wall-clock timeout would violate that invariant
    (`guarded.py`'s own docstring says this plainly). The mitigation shipped instead is
    `orchestrator/worker.py`'s heartbeat lifetime cap (`heartbeat_max_total_s`, default 15
    minutes): a hung node stops being heartbeated once the cap is reached, so `sweep_abandoned`
    can eventually reclaim the job — this bounds how long a hung run can hold its lock, not how
    long the node itself may run. A real per-agent wall-clock timeout (a connection-per-thread
    design, or a cooperative deadline each agent checks itself) is not built. Owner: Nikhil.
    Due: Week 2.

## 2026-12-03 — CCR-001 decisions (ingestion/intake)

38. **`account_no_hash` must move to an HMAC with a deployment secret before any real account
    number is hashed or stored — MUST, gates real-data onboarding.** `BankStatement.account_no_hash`
    (`parsed.py:43`) is an unsalted SHA-256 of a 9-18 digit account number, brute-forceable offline in
    minutes. Accepted for synthetic data through Week 1-2 (`docs/contracts/decisions/
    CCR-001-decisions.md`, decision J2); recorded here so the gate cannot be silently skipped when real
    onboarding starts. No HMAC key-management scheme (where the key lives, who rotates it) exists yet
    in this repository; building one is a precondition, not a follow-up, of ingesting any real bank
    statement.

## 2026-12-03 — Approval-invariant hole: stale run transitions and duplicate decisions

39. **A late or duplicate worker could resurrect an already-decided case and get a second,
    conflicting decision accepted.** Reproduced: after `finalize_decision` APPROVE, a late or
    duplicate worker replaying a stale job called `begin_run` then `reach_human_gate` for the
    same `run_no`, moving the case `APPROVED -> RUNNING -> AWAITING_APPROVAL` again; a second
    `finalize_decision` (REJECT, built against the now-fresh `case_version`) was then accepted
    — two decision rows on one case, one of them final and contradictory. Fixed in three parts:
    (a) `store/lifecycle.py` now guards `begin_run`/`reach_human_gate`/`fail_run` against a
    module-level table of the case statuses each may start from, raising `StaleRunError` (no
    write, no audit event) otherwise — `reach_human_gate`/`fail_run` also require the run row
    itself to still be `RUNNING`, so a second `fail_run` call for an already-`FAILED` run is now
    refused too, superseding that function's earlier idempotent-replay behaviour; (b)
    `store/decisions.py`'s `finalize_decision` now refuses a second decision for a `(case_id,
    run_no)` that already has one, reusing `StaleApprovalError` (`E-DEC-001`) since the
    request's assumed "no decision yet" state is exactly the kind of staleness that code already
    means; migration `0004_one_decision_per_run.sql` adds a `UNIQUE` index on
    `decisions(case_id, run_no)` as a database-level backstop; (c) `orchestrator/worker.py`
    catches `StaleRunError` from `graph.run_once` and completes the job `SUCCEEDED` with
    `error_code="SUPERSEDED"` rather than retrying or raising, and its heartbeat thread now
    stops and sets a `lost_ownership` flag on a rejected heartbeat or a `sqlite3.Error`, which
    `run_one_job` checks right after the graph returns — a worker that has lost the job's lock
    never marks it complete. See the amendment to entry 37 above for condition 3's honest state
    and the heartbeat-cap mitigation this block also added.

## 2026-12-04 — Silent-write tables: second-write rules (contracts 0.2.6)

40. **`StoreAgentWriter` no longer silently drops a second write that differs.** Before this,
    every table used `INSERT OR IGNORE`, so a re-run (Cash-Flow re-check, Structuring loop-back)
    that produced different content under the same id was lost without a trace. Decisions, with
    the full table in `docs/architecture/store.md`: `metrics`, `risk_assessments`, `proposals`
    REPLACE with one `RECORD_REPLACED` audit event per replaced row (a new generic
    `AuditAction`, contracts 0.2.6, instead of one member per table; `policy_results` keeps its
    own); `cam_versions` fails closed (same hash = no-op, different hash raises
    `ConflictingWriteError`; a CAM rewrite is a new `version_no`); `objections` keep the first
    and raise on a difference in a material field (severity, blocker class, origin, status,
    phase), so a CLEARED answer can never be overwritten by an OPEN re-raise; (superseded by entry 41) `findings` keep
    the first and raise on any difference (revisit after the freeze if Fraud legitimately
    rewrites). Every replace path first checks the run is still `RUNNING`
    (`lifecycle.require_running_run`), else `StaleRunError`, so a late worker cannot rewrite a
    decided run. `latest_proposal` got a deterministic tie-break. `subject_ref` is
    `<table>:<id>` cut to the 64-character cap by a fixed-length id prefix (never silently any
    other way); `error_code` carries the old hash as detail, not an error. No API error code
    was added or mapped. Reason: silent loss is the failure mode the audit chain exists to
    prevent. Week 2 (owner Nikhil): a step marking objections `SUPERSEDED` when a later
    Challenger round no longer raises them. The graph does not loop yet, so none of these paths
    run in production code today.

41. **Amendment to entry 40: `findings` REPLACE, not keep-first-and-raise.** (Nikhil, 4 Dec 2026,
    from Sathwik's answer, finance REQUESTS item 5.) A Fraud re-run after a re-route rewrites
    the same finding ids with the same content except the GST-versus-bank finding
    (`BANK_ABOVE_GST`), re-checked on `TOTAL_INFLOW_ADJ`: its params, severity and `ev_ids`
    change under one id, so "different content raises" would crash a legitimate re-check. Now
    like `metrics`: a changed finding replaces the row in one transaction with one
    `RECORD_REPLACED` event (old hash in `error_code`), only while the run is `RUNNING`;
    identical content is a no-op with no event. Reason this is safe: every other finding is
    deterministic, so an unexpected `RECORD_REPLACED` now exposes a non-deterministic writer.
    Removal of a finding that no longer applies is NOT implemented (open question to Nikhil).

42. **Findings removal: a withdrawn finding is REPLACED with status `SUPERSEDED`; not implemented
    yet.** (Nikhil, 4 Dec 2026.) A finding that no longer applies (the first-pass
    `BANK_ABOVE_GST` when the adjusted check comes out WITHIN) is marked by replacing it with the
    same `finding_id` and `status=SUPERSEDED`, through the existing replace path; one
    `RECORD_REPLACED` event records it. No contract field and no `AuditAction` is added.
    `list_findings` (the raw store listing) is unchanged and still returns SUPERSEDED rows, so
    the audit view and the officer UI can show what was withdrawn. `StoreCaseReader.findings()`
    (the agents' view) will exclude SUPERSEDED findings, so Challenger, CAM Writer and the
    scorecard never see them; a test must pin both behaviours (owner Nikhil, Week 2). Sathwik's
    Fraud agent writes the SUPERSEDED version itself when a re-check withdraws a finding (his
    Week 2 item; deterministic because the id is known). Rejected: Option B, a batch write that
    replaces every finding of an agent, because it is a bigger change and a crash mid-batch would
    drop findings.

43. **Known limitation: all 13 objection codes are exempt from `ev_ids`.** The `Objection`
    validator uses the whole `OBJECTION_CODES` set as the "no `ev_ids` needed" set, so every
    code is currently exempt, although `challenger_design.md` says most `CHK_*` objections must
    cite evidence. Accepted for contracts v1.0 because: the checklist is deterministic code that
    builds its own `ev_ids`; the LLM path drops any objection with empty or unknown `ev_ids` in
    post-processing; some checklist rows cite things that are not `EvidenceId`s
    (`CHK_FALLBACK_USED` cites LLM call ids, `CHK_BINDING_NOT_REQUESTED` cites a proposal id),
    so a clean split needs design work first. Mitigation required in Week 2 (owner Saket): a
    test per `CHK_*` code asserting that the checklist emits non-empty `ev_ids` wherever
    `challenger_design.md` section 2 names evidence. Revisit the exempt set after v1.0 through
    a CCR if needed.

## 2026-12-06 — Structuring agent ownership

44. **Structuring agent ownership moves from Saket to Nikhil (6 Dec 2026).** Reason: Saket carried
    four agents plus the LLM layer. Week 1 deliverables unchanged. Saket writes a short handover
    note (inputs from Policy, binding-constraint rule, open questions). Structuring is
    deterministic and built in Week 3. Fallback owner: Sathwik (owns `emi_amort` and
    `max_principal_for_emi`).

## 2026-12-07 — Week 2 team setup (BOARD.md section 8)

45. **Week 2 decisions D-8.1 to D-8.9, recorded from `docs/team/BOARD.md` section 8 (the detail
    lives there; if a decision changes, section 8 is edited in the same PR).** Written
    on Nikhil's delegation (6 Dec 2026); Nikhil may overrule any of them here.
    - **D-8.1:** the Week 2 gate is split. G2a "spine" Fri 11 Dec 22:00 (tag `week2-done`);
      G2b "tail" Tue 15 Dec 18:00 (tag `week2-tail-done`, one extra promotion to `main`).
    - **D-8.2 to D-8.8:** reassignments and moves. Nikhil: NK-04 to Saket (W2-SK-10), NK-07 to
      Saket (W3-SK-04), chaos suite to Sathwik (W3-SW-02), NK-08/09/10 to Weeks 3-4, owners
      register their own agents. Hansika: GST-3B and financial-statements parsers to Sathwik
      (W3-SW-01), KYC/Udyam/bureau/loan-application parsers to Rishith (W3-RS-07). Saket and
      Rishith: rows moved to Week 3 as listed. Structuring stays with Nikhil in Week 3
      (fallback Sathwik if Nikhil is more than 1 day behind on Wed 16 Dec).
    - **D-8.9:** conditional list, built only if capacity remains: GST-1/ITR parsers and
      reconciliations (Wed 16 Dec), real per-agent timeout, extra bank layouts, OCR and
      store-backed login lockout (all Mon 21 Dec), realistic narrations (Thu 17 Dec), red-team
      corpus review (hardening window). Anything not built by its date is removed from the deck
      and README as a claim and listed as a known limitation.
    Entry 43 corrected in the same PR: the objection-code count is 13, not 12
    (`CHK_CAM_INSUFFICIENT_EVIDENCE` was added in contracts 0.2.6).

46. **D-R1 (6 Dec): R-SW-01 answered in `BOARD.md` section 7.1:** `PERIOD_GAP`/`MISSING_FILING` split,
    `BANK_TO_GST_RATIO` on raw credits, `T-A69-01` flipped by removing only the xfail marker.

## 2026-12-06 — Answers of 6 Dec 2026

47. **Answers of 6 Dec 2026** (Nikhil). Full text also in `docs/team/BOARD.md` section 7.1.
    - **a. Structuring (to Saket, PR #83, handover note section 5):**
      1. `DSCR_PROFORMA`: Structuring writes it as a CALCULATED metric using the existing
         `dscr_proforma` formula, `agent=STRUCTURING`, the same period on every run, via the
         metric replace path, so a Fraud re-route creates no duplicate. Policy pass 2 reads it
         from `CaseReader.metrics()`.
      2. Node order: Structuring, Policy pass 2, Challenger. Policy runs twice. A Fraud re-route
         re-runs Structuring and pass 2.
      3. `NONE_FEASIBLE`: keep the requested tenure, amount 0, `sanctionable=False`. A missing
         risk grade also gives `NONE_FEASIBLE`.
      4. `cfads_annual_paise` is OPEN. No metric code carries CFADS. Existing debt service can
         come from `EMI_OUTFLOW` x 12. Recommended: a small CCR adding `CFADS_ANNUAL` as a
         Cash-Flow metric. Wait for Sathwik's R-SK-02 answer; if there is none by Wed 9 Dec
         12:00, Nikhil writes the CCR.
      5. Requested tenure below 12: round up to 12 and record `TENURE_LIMIT`. Otherwise the
         nearest allowed tenure at or below the request.
      6. CONSERVATIVE scenario: accepted, with a property test (never larger than RECOMMENDED,
         DSCR never lower).
    - **b. R-SW-03 ANSWERED: agree.** The 4 xfail markers stay in the Cash-Flow PR; a new test
      proves the five Cash-Flow metrics beside them; the markers (never the assertions) come off
      in the W2-SW-04 PR with Fraud's RANGE `BANK_TO_GST_RATIO`. The G2a line "four xfailed
      tests now passing" moves to Wed 9 Dec.
    - **c. R-SW-04 ANSWERED: no CCR.** The graph reads the `REQUEST_RECHECK` message from typed
      state and passes `inputs_ref` entries `recheck_message_id` and `recheck_ev_ids`
      (comma-separated). Cash-Flow validates the ids (an unknown id or a debit gives
      INCONCLUSIVE plus an error).
    - **d. Policy stage:** the stage of Policy (pass 1 or pass 2) is passed in by the graph (two
      nodes), not inferred from whether a proposal exists. Reason: after a Fraud re-route the
      old proposal is still in the store, so pass 1 would run as pass 2.
    - **e. R-SW-05 ANSWERED: agree.** `DSCR` keeps citing the 3 existing input ids and stays OK.
      The generator gets the missing F evidence id for `current_maturities_ltd_paise` in W3-NK-03
      (Nikhil's task). Priority P1, due Week 3 (not Fri 11 Dec). Before the final demo every
      number must trace to all of its inputs.
    - **f. Challenger retires its own stale objections.** After computing the new set, the
      Challenger writes SUPERSEDED for any OPEN checklist-origin objection of this run whose id
      is not in the new set. Never CLEARED. (This uses the OPEN to SUPERSEDED replace added in
      PR #80, W2-NK-02.)
    - **g. Agent statuses reach the Challenger through `inputs_ref["agent_statuses"]`**
      (for example `"FRAUD=OK,CASH_FLOW=FAILED"`), written by the graph, because `make_run` is
      built once at worker start and cannot see the statuses of one run.
    - **h. Note: INCONCLUSIVE because an input is missing gives a HARD objection with no
      evidence id** (scenario B `DSCR`: no financial statements). That is correct, not a gap:
      there is nothing to cite. The UI and the CAM must show "required document missing" for
      it. `tests/challenger/test_entry43.py` is the only guard that Challenger objections cite
      evidence (the contract exempts these codes from the `ev_ids` rule), so it is never
      weakened.
    - **i. POL-RSK-001 trace closed.** `RISK_GRADE_AVAILABLE` is a BOOL
      (`get_risk_assessment` is not None). It is False with no assessment, so the HARD rule
      FAILs, which is correct. Real bug: an INCONCLUSIVE grade counts as available. Saket fixes
      it in `case_facts.py`.
    - **j. New W2-NK-03b:** `load_scorecard()` at worker start next to `load_active_bundle()`;
      refuse to start if the hash differs from `SCORECARD_V1_HASH`; Rishith registers his Credit
      Risk `make_run_from_text` using it (decision D-8: each owner registers their own agent).
      P0, 0.25, due Wed 9 Dec. Nikhil's load becomes about 6.25 days; the cut order is
      unchanged.
    - **k. New W2-SW-12 (Sathwik):** one generator batch, backward compatible, dry run still 0
      mismatches: bureau report `kind` and `history_months`; evidence for name, PAN, GSTIN and
      commencement date; Udyam number in the portal format; a real GSTIN state code (not 00);
      the F evidence id for `current_maturities_ltd_paise` (R-SW-05). P1, 1.0, after W2-SW-04,
      due Fri 11 Dec; if he is more than a day behind at Wed 18:00 it returns to Nikhil. R-SW-05
      is removed from W3-NK-03 (item e above is superseded on the owner and date).
    - **l. "Fraud finished this run"** means a `BANK_TO_GST_RATIO` metric with RANGE scope exists
      for the run, in any status. A failed Fraud shows through `CHK_AGENT_FAILED`. Sathwik
      confirms that Fraud always writes it.
    - **m. R-SW-06 ANSWERED.** (a) Exception granted: Sathwik edits `synthetic/generator/` for
      W2-SW-12 only, limited to: bureau `kind` and `history_months`; evidence for name, PAN,
      GSTIN and commencement date; Udyam format; GSTIN state code; the F evidence id for
      `current_maturities_ltd_paise`. Tier 1 review by Nikhil. The exception lapses when that PR
      merges. Fraud injection and scenario definitions stay with Nikhil. (b) GSTIN state code 36;
      the check digit stays invalid on purpose (privacy rule MASTER_PROMPT 3.7; Rishith's
      validator does not check it). Generator tests: every generated GSTIN fails the real GSTIN
      checksum (the algorithm lives inside the test only); the embedded PAN matches the pattern
      with a valid holder-type letter. (c) `history_months` is the months of credit history in
      the bureau report as the scorecard reads it (thin file: under 6 months); Rishith's
      definition governs. The Fraud ratio rule (item l) is accepted. The real Intake agent's
      acceptance test gains: a case with no applicant bank statement ends INCONCLUSIVE or
      blocked and never reaches `AWAITING_APPROVAL`. Rishith's W2-RS-03 gains: "Fraud done"
      means the ratio exists and the run is `AWAITING_APPROVAL`.
    - **n. W2-RS-08 decided on 6 Dec.** Q1 (P12): `min_scored_weight_pct` 70 to 80, scorecard
      version 1.1.0. Condition: a test that scenarios A and C score with all factors present.
      Rishith's PR lands by Tue 8 Dec, before `load_scorecard()` pins `SCORECARD_V1_HASH`
      (W2-NK-03b). Q2 (R-RS-02): an EXACT cycle gives CRITICAL (grade cap E, and `E-DEC-002`
      refuses scenario B); a POSSIBLE match is at most MEDIUM and never caps the grade. Sathwik
      implements it in the Fraud agent (W2-SW-07).
    - **o. R-SW-07 CORRECTION (7 Dec).** The earlier reason was wrong. Scenarios A and C have a
      12-month applicant bank statement (1 Apr 2025 to 31 Mar 2026), one whole-FY GSTR-3B, and
      ITR and FS for FY2025-26. ITR or FS vs GST would align over the FY and give 5.0x. The
      decision stands: nothing is built, W2-SW-09 stays conditional. New W3-NK-03 item: the
      generator's ITR and FS revenue follow GST turnover on the clean scenarios (A and C), so
      the clean case is consistent. If an ITR check is built before that, A would get a false
      `ITR_MISMATCH`.
    - **p. R-SW-08 ANSWERED.** (a) A private generator helper computes the valid GSTIN check
      character and writes the next one in base 36 (deterministic, no extra RNG draw, so no
      other value moves); the test keeps its own independent copy of the algorithm. This
      relaxes the earlier "algorithm only in the test" rule. (b) Sathwik bumps
      `GENERATOR_VERSION` to 0.2.0 and regenerates the labels in his PR; the label diff may
      show only the version field and new fields. (c) PAN holder letter C for private limited
      companies (not T), because Rishith's KYC compares the letter with the entity type. All
      three stay inside the W2-SW-12 exception.
    - **q. Baseline (7 Dec):** `integration` 3f16693, `make check` 2266 passed, 4 xfailed. The
      four xfails are the T-A69 markers, removed in PR #98.
    - **r. Integration was red from #80 (2d54b1d) until the fix PR #102 merged.** Cause: #80 x
      #84. #80 makes `CaseReader.findings()` hide SUPERSEDED findings; #84's `test_t_pag_14`
      read the superseded finding through it. Nikhil decided to fix the test (a one-time
      exception to the file-ownership rule), not the agent or #80; no assertion was weakened.
      Lesson: a PR that changes a shared reader method must grep the tests for callers
      (CONTRIBUTING, "Before you merge").

## 2026-12-07 — Answers of 7 Dec 2026

48. **Answers of 7 Dec 2026** (in Nikhil's absence, on his standing delegation; Nikhil may
    overrule). Full text in `docs/team/BOARD.md` section 7.1.
    - **R-HK-01 accepted:** `ctx.ingest` is wired to the real `IngestionService` with the real
      Intake agent (W2-NK-06); Intake may finish Mon 14 Dec.
    - **R-HK-04:** worker containers need an init process; recorded as a requirement for the
      worker compose service, not built (no such service this week).
    - **R-HK-05 PROPOSED, needs Nikhil:** the contract (1-based T rows, CCR-001 item 12a) wins;
      recommend one dedicated generator PR changing `row=seq` to `row=seq + 1`.
    - **R-SW-11 (a):** the recon note 8.3 thresholds stay kernel constants. **(b) PROPOSED, needs
      Nikhil:** a reversal raises `REVERSAL_PATTERN` and not also `ROUND_TRIPPING` (D-R1, one
      fact one finding), with the tests listed in 7.1.
    - **R-RS-03 accepted:** four F evidence ids for the bureau fields in `build_bureau_report`,
      additive, in a separate generator PR.
    - **R-RS-04 PROPOSED, needs Nikhil:** the API names the reason for a case with no review
      packet and never offers Approve; the worker still moves the case to `AWAITING_APPROVAL`.

## 2026-12-13 — Week 2 settlement

49. **Week 2 settlement** (Nikhil's orchestrator session, Sun 13 Dec 2026). Four points.
    - **a. Two commits carry a co-author trailer naming an AI tool: LEAVE.** `1cab8fd` and
      `3de7968`, both Hansika's, came in with #154 (merge `39f1525`). The range `b2172df..37ba217`
      was searched for a co-author trailer and for a tool-credit footer: those two commits are
      the only hits. Decision: leave them. No history is rewritten and nothing is force-pushed.
      The project rule (no AI attribution in commits, PR titles or PR bodies) stands for every
      later commit.
    - **b. One unexplained red run, cause unknown.** The fresh check on `11a5cdc` (Thu 10 Dec)
      failed one test:
      `test_run_02_file_check_failures_come_back_as_results_not_child_errors[data2-TRUNCATED_OR_CORRUPT-E-UPL-004]`
      (3575 passed, 5 xfailed, 1 failed, 30 min 41 s against the usual 10 to 17 minutes). The
      traceback was lost because the next check overwrote the output file. The next two full runs
      on later tips passed (`37ba217` on Thu 10 Dec, and again on Sun 13 Dec from an export). A
      load explanation is a guess, not a finding: the test uses the default 120 s limit. From now
      on each check keeps its own output file (`~/wt/checks/<sha>.out`), so the next occurrence
      leaves a traceback. Open.
    - **c. Approvals.** Every approval given so far in the merge batches came from the Nikhil
      login, by `gh pr review --approve` in the merge scripts. #133, #154, #175 and #178 were
      merged with no review on them at all. Decision: from Week 3 a teammate reviews and
      approves each Tier 1 code PR (the author never approves their own); the Nikhil login is not
      a substitute for a second reader.
    - **d. Week 2 is closed on `integration` at `37ba217`.** Every owner's final block is merged
      and no PR is open. Fresh check of Sun 13 Dec on that commit, run from a `git archive`
      export of it (no `.git`): "All checks passed!", "616 files already formatted", "Success: no
      issues found in 215 source files", "Contracts: 5 kept, 0 broken.", "3576 passed, 5 xfailed
      in 1692.53s (0:28:12)", exit 0. The five xfails are strict and none is edited here; T-FRA-21
      flips at gate G2b (Tue 15 Dec). Thu 10 Dec check of the same commit in a worktree:
      3576 passed, 5 xfailed, 1017.51 s.

## 2026-12-14 — Week 2 settlement follow-up

50. **Week 2 settlement follow-up** (Nikhil's orchestrator session, Mon 14 Dec 2026). Entry 48 is not edited; this entry corrects it.
    - **a. R-HK-05 was AGREED on Tue 8 Dec 2026** (BOARD 7.1, with its conditions: one dedicated generator PR, every golden evidence id and every test that names a `T` id re-checked inside it). That supersedes the word "PROPOSED" in entry 48.
    - **b. Dates.** R-HK-04, R-HK-08, R-HK-09, R-HK-10 and R-HK-11 now have the needed-by date Wed 16 Dec (Week 3 planning). R-HK-05 stays "not before Wed 16 Dec".
    - **c. Rows added to the board:** R-HK-06 (open, no owner decision or date in the source: TBD by Nikhil) and R-HK-07 (stays OPEN, possibly answered by #146, Hansika to confirm). The BOARD 7.1 paragraph for R-RS-04 now says DONE (#159).
    - **d. A clean `npm ci` passes.** From a `git archive` export of `06204e9` (main, no `.git`), in a throwaway anonymous volume over `web/node_modules` (the shared volume untouched), run as root in the `web` service: `npm ci` added 119 packages, exit 0; typecheck exit 0; `npm test` exit 0. The test counts were not captured in that run.

## 2026-12-14 — Gate G2b scope, T-FRA-21 and the SEC fact

51. **G2b scope, T-FRA-21 and the SEC fact** (owner: Nikhil, Mon 14 Dec 2026). Three decisions.
    - **D1. G2b: the real Intake agent is tested with a fake ingest port,** as the W2-HK-06 row says. The `ctx.ingest` part of G2b ("real Intake agent through `ctx.ingest`", BOARD 8.3) is **not met**. It was moved to R-HK-01 (Week 3). The BOARD rows W2-HK-06 and W2-NK-06 already said so; the G2b row of 8.3 had not been updated, and is now.
    - **D2. T-FRA-21.** Sathwik changes the test setup (`_graph_run`) to pass the real policy bundle. The assertion text stays unchanged, and the strict xfail is removed in the same PR. Due Tue 15 Dec 12:00; Nikhil reviews it. Until then the test does not flip by itself, because `_graph_run` passes no policy bundle (the real Policy agent and the real Challenger are only used when a bundle is wired in `graph._resolve`). `test_t_fra_21_replacement_scenario_b_case_ends_blocked` covers "scenario B ends blocked" in the meantime.
    - **D3. SEC (`POL-SEC-001`, fact `SECTOR_CODE`).** Saket writes a short design note on Wed 16 Dec, before any code: the sector codes the policy uses, the proposed NIC-to-sector mapping, and the effect on the policy bundle hash.

## 2026-12-14 — Week 3 plan decisions D-W3-1 to D-W3-6

52. **Week 3 plan decisions** (owner: Nikhil, Mon 14 Dec 2026). The plan is `docs/team/week3_plan.md` (section 8); BOARD 8.10 points to it. Six decisions:
    - **D-W3-1.** Sathwik builds the Structuring planner (a pure function); Nikhil owns Structuring and reviews it. If the planner is not in review by Thu 17 Dec 18:00, Nikhil takes it back.
    - **D-W3-2.** Hansika builds the R-HK-01 ports (store adapters, file store, context provider, `ctx.ingest` hook); Nikhil reviews as Tier 1. It also clears R-HK-10 and R-HK-11.
    - **D-W3-3.** CCR-005 reads and the timeout design move to the conditional list.
    - **D-W3-4.** GST-1/ITR and OCR stay unbuilt.
    - **D-W3-5.** The approval gate refuses APPROVE on a non-sanctionable or zero-amount proposal, with E-DEC-006 and its own message; no new error code. Done in #186.
    - **D-W3-6.** The NIC-to-sector table lives inside the policy bundle (a `sector_map` key), so the policy hash covers it. This changes the policy hash. No test pins a literal hash, and cases pin the hash per run.

## 2026-12-14 — History cleanup: AI co-author trailer removed

53. **One-time history rewrite to remove an AI co-author trailer** (owner: Nikhil, Mon 14 Dec 2026). The owner authorised the rewrite, and the force-pushes it needed, on 14 Dec 2026.
    - **What.** Two commits of PR #154 (`1cab8fd` and `3de7968`, author hxlatte) carried an AI co-author trailer, which made that co-author appear in the repository's contributor list. The trailer lines were removed from those two commit messages and from nothing else.
    - **Method.** A minimal rewrite: only those two commits and their descendants were re-created, 38 commits in all. 18 refs changed: 17 branches (including `main` and `integration`) plus the `week2-done` tag. Every other commit and ref kept its SHA. 161 signed commits kept their signature; the 14 signed commits among the 38 lost it, as any changed commit does. No tree, author, committer or date changed, and tree equality was verified for every changed ref. A full mirror backup was taken before the rewrite and is kept.
    - **Old to new SHAs.** `main`: `06204e99742a` to `cf3611198ecdd69c773524ce24ebab6ac16146fd`. `integration`: `d4c09ef47ea5` to `580dd5844c6475301a033ad6e6abd5f4a8406068` (it has moved on by merges since). `week2-done` tag object: `f938aff9be` to `21c25cabfc`; its target: `06204e99` to `cf361119`.
    - **Older text.** SHAs quoted in entries 49 to 51 and in `docs/team/BOARD.md` before this date refer to the old history. The old-to-new commit map is kept by the owner, outside the repository. The old objects stay reachable through `refs/pull/*` until GitHub support purges them (request pending).
    - **Team rule recorded.** Attribution is switched off in each person's tool. Before pushing, check the last 10 commits with `git log -10 --format=%B | grep -i -E "co-authored|generated with"`; it must print nothing. No AI attribution in commits or PR text (MASTER_PROMPT section 11, item 4).
## 2026-12-15 — Gate G2b passed

54. **G2b recorded as PASSED** (owner: Nikhil, Tue 15 Dec 2026). The full local check on `integration` tip `1ca253a` (`make check` in a fresh tree on exactly that commit) is green: **3593 passed, 4 xfailed, 0 failed, in 11 min 25 s.** The four xfails are the strict ones expected: T-API-121 for A, B and C and T-API-122 (they need the real Structuring and CAM Writer agents; Week 3). The amended G2b row of BOARD 8.3 (entry 51) was read clause by clause against the tests on that tip:

    | # | Clause | Test and file | Result |
    |---|---|---|---|
    | 1 | Real Fraud agent detects B with transaction `ev_ids` on every cycle edge | T-FRA-20, `tests/fraud/test_fraud_findings.py`; T-FRA-21 ties the objections to the cycle's transaction ids | met |
    | 2 | `MULTIHOP_NOT_ASSESSABLE` for the single-account variant | `tests/orchestrator/test_real_agents_a_b.py`; T-FRA-22 | met |
    | 3 | Re-route loop on the real Fraud agent | `tests/orchestrator/test_graph_real_recheck_b.py`; `tests/orchestrator/test_graph_reroute.py` | met |
    | 4 | Real Intake agent tested with a fake ingest port | `tests/intake/test_intake_agent.py` (INT-01 to INT-15) | met by amendment (entry 51, D1: the `ctx.ingest` wiring is R-HK-01, Week 3) |
    | 5 | APPROVE with no policy results blocked (E-DEC-006) | T-API-64 in `tests/api/test_decisions.py`; T-API-130 | met |
    | 6 | An LLM cannot override a HARD rule through the real graph | T-LLM-HARD-01, 07 and 08 in `tests/orchestrator/` | met |
    | 7 | B after the objection is answered: E-DEC-002 through the real graph, E-DEC-006 through `POL-FRD-001` with the Challenger stubbed, class unchanged | `tests/orchestrator/test_g2b_gate.py::test_scenario_b_answered_objection_then_approve_is_still_refused`; T-LLM-HARD-01 | met |
    | 8 | T-FRA-21 passes unweakened | `tests/fraud/test_fraud_findings.py::test_t_fra_21_scenario_b_case_ends_blocked` | met, kept and strengthened: the original assertion line (`assert blocking, "scenario B must refuse APPROVE (E-DEC-002)"`) stays; assertions that the block comes from the circular-trading finding (`CHK_CRITICAL_FINDING` and `CHK_POLICY_HARD` open, blocking, carrying the cycle's transaction ids) and a negative control, T-FRA-21b, were added (#203) |
    | 9 | A, B and C green end to end with real agents | `tests/orchestrator/test_real_challenger_graph.py` and `test_policy_wiring.py` (A, B, C); `test_real_agents_a_b.py` (A, B); API row T-API-120, 123, 124, 125, 127 and 128 pass | met |
    | 10 | Decision screen finished | browser run `docs/demo/w2-rs-03/` (`README.md`, `run_log.txt`, screenshots `A1` to `C5`): on the DEV ONLY demo cases A approve works, B shows no Approve button and the server refuses an approve with E-DEC-002, C shows the answer, the stale refusal E-DEC-001, E-DEC-007 and the approval; `RESULT: all three flows passed`. `real-worker/` in the same folder shows the cases the real worker completed: no review packet, no Approve button | met on demo data. For real-worker cases the screen shows "no review packet yet", because the real Structuring agent is Week 3 |

    - **After the tip.** PRs #201, #202, #207 and #212 were merged after `1ca253a`; `integration` is at `ba8f033` (checked by GitHub's `check` on each head, not by a new full local check).
    - **Not claimed.** The decision screen on a case the real pipeline completes needs a loan proposal, which needs the Structuring agent (Week 3, steps 7 and 8).

## 2026-12-15 — R-HK-13 Option A, process rule, generator, chaos and scoring rulings

55. **R-HK-13 decided: Option A** (owner: Nikhil, Tue 15 Dec 2026). Statement context is held in `document_slots(doc_id, case_id, role, account_type, holder_key, bank_ifsc)`. The row is written at upload finalise from fields the officer sends, and a `StatementContextProvider` reads it. Detail: `docs/architecture/ingestion/R-HK-13.md`.
56. **INTERIM `account_no_hash` and E-ING-012** (owner: Nikhil, Tue 15 Dec 2026). Until the HMAC scheme exists, `account_no_hash` is built from the case id, the bank identifier, the holder key and the masked account number. Four conditions apply: (1) it is named INTERIM everywhere (`INTERIM_ACCOUNT_HASH`); (2) it is never a secret and never an identity; (3) it is replaced when the HMAC scheme exists, and a test fails the build if HMAC lands while the interim function is still called; (4) two different accounts are never merged, and a same-hash conflict with a different holder key or account type is refused with E-ING-012 (`ingest.account_conflict`, 422, not retryable, added by R-HK-14 in contracts 1.3.0, fixed-word-set detail, no digits and no holder name).
57. **Process rule for small PRs** (owner: Nikhil, in force from Tue 15 Dec 2026 11:26). A small PR merges on a green `check` on its exact head SHA. The full local check runs only at gate tips. The base line is read before merging.
58. **Generator rulings** (owner: Nikhil, Tue 15 Dec 2026). Payer names go on the buyer sales credits only, and the cycle legs are unchanged. `party_key` comes from `party_key_v1`. The generator draws nothing new from the RNG, and no existing evidence id moves. Hold-out seeds are not touched. The generator version becomes 0.7.0. The PR reports EXACT, POSSIBLE and DIFFERENT per variant kind, and the INFLOW_CONCENTRATION understatement against the label's true share, as measured. Variants are not tuned to make A pass.
59. **Chaos suite K1 to K16 accepted** (owner: Nikhil, Tue 15 Dec 2026). The list is in `docs/architecture/benchmarks/chaos_suite_design.md`. Replay must produce zero `RECORD_REPLACED` and zero `POLICY_RESULTS_REPLACED` events. The suite runs on demand and once before G4, not nightly.
60. **Scoring rules** (owner: Nikhil, Tue 15 Dec 2026). Policy findings are not scored. B's label also expects GST_BANK_MISMATCH at least HIGH, because the planted cycle credits of 5,000,000 paise each push bank inflow over the 1000 bp tolerance (1863 bp for seed 1). HIDDEN_TEXT scoring 0 of 20 is a missing scanner wire, not a model result, and the deck marks it PLANNED.

## 2026-12-16 — Slot identity

61. **Slot identity and the same-account case** (owner: Nikhil, Wed 16 Dec 2026). A slot's identity is case, bank, holder, account type and the last four digits of the masked account number. Two accounts that collide on all five cannot be told apart from the masked number, so the interim hash cannot separate them. PR-B adds a refusal when a second statement's period overlaps an existing one in the same slot (`E-ING-012`). This amends condition 4 of entry 56: the same-hash check refuses a different account type, and a "different holder key" cannot collide by construction, because the holder key is part of the hash input.


## 2026-12-21 — Week 3 catch-up rulings

62. **Scanner findings raise an overridable objection** (owner: Nikhil, Mon 21 Dec 2026). Hardening item 39 is approved: an Intake finding `HIDDEN_TEXT`, `TAMPER_METADATA`, `ACTIVE_CONTENT` or `INJECTION_PHRASE` at MEDIUM or above raises one OVERRIDABLE objection under a new code (`CHK_SCAN_SIGNAL`); LOW raises none, and CRITICAL stays `CHK_CRITICAL_FINDING` (HARD). The contract change request is written today (`docs/ccr/CCR-008_scanner_objection.md`). Hansika and Saket implement it by Wed 23 Dec 2026; if it is not merged by then, the deck says hidden-text blocking is PLANNED.
63. **Cuts for Week 4** (owner: Nikhil, Mon 21 Dec 2026). The GST-1 and ITR parsers and OCR are cut. The timeout design stays a documented note; the 15-minute heartbeat cap is the documented limit. The demo uses the seeded-documents fallback and says so on every screen that shows a case.
64. **W3-RS-06 declined** (owner: Nikhil, Mon 21 Dec 2026). No store-backed login lockout in this build. The in-memory lockout stays, and its limit (a restart clears it) is written in the deck and the security notes.
65. **`app.state.upload_service` is Hansika's** (owner: Nikhil, Mon 21 Dec 2026). Hansika sets the upload service on the API app (`api/app.py`) with its test, due Tue 22 Dec 2026. Until then the upload routes answer 503 and the upload screen runs on its STUB client only.
66. **Generator 0.7.0 rulings** (owner: Nikhil, Mon 21 Dec 2026). (a) `credit_buyers` is added to `NOT_SCORED` in `benchmarks/accuracy/labels_adapter.py`, with a one-line reason; this is Nikhil's written OK to touch Sathwik's directory for that line. (b) T-FRA-23 and T-CAM-121 expect exactly three LOW `POSSIBLE_SAME_PARTY` findings on A and on C: two near-spellings of one buyer and the planted look-alike pair of two different buyers, each citing its two credits, raising no objection, with A and C still approvable. (c) `CLAIM_NO_FRAUD_SIGNALS` is no longer in the A and C memo. (d) The accuracy scorer counts a leftover LOW finding as unexpected, not as a false positive, so no label is changed; precision is 40/40 before and after (seeds 1 to 20). Implemented in PR #287 (IN_REVIEW).
67. **Seed variety before any hold-out run** (owner: Nikhil, Mon 21 Dec 2026). Dates and narrations vary per seed in generator 0.8.0 (Week 4, Sathwik). No hold-out seed (1000 to 1019) is run before 0.8.0 is merged.
68. **POSSIBLE-link merging: measure only** (owner: Nikhil, Mon 21 Dec 2026). The Cash-Flow path keeps `max_nodes_for_possible=0`; `INFLOW_CONCENTRATION` stays a lower bound (hardening items 25 and 26). The merged reading is measured and reported next to the shipped one, never used as the default.
69. **Status after an abandoned job (K15)** (owner: Nikhil, Mon 21 Dec 2026). When the sweeper abandons a job whose run is still the case's live run, the run is FAILED and the case INTERRUPTED in the same transaction, with a `RUN_FAILED` event after `JOB_ABANDONED` (hardening item 30). A new run starts from INTERRUPTED; INTERRUPTED is never approvable (E-DEC-001). This answers question 2 of `chaos_suite_design.md` for K15. Implemented in PR #286 (IN_REVIEW).
70. **Chaos rule for `RECORD_REPLACED`: equal to the clean run, never above it** (owner: Nikhil, Mon 21 Dec 2026). This amends decision 3 of `chaos_suite_design.md` section 7 ("zero on every replay"). The first chaos group (K1 to K4, #306) showed that scenario B's clean, uninterrupted run already has one `RECORD_REPLACED`: Fraud's re-check loop rewrites its `GST_BANK_MISMATCH` finding with a different payload on the second pass. So on every replay the number of `RECORD_REPLACED` and `POLICY_RESULTS_REPLACED` events must equal that scenario's clean-run baseline (A 0, B 1, B-single 0, C 0) and never exceed it, and the replaced record's evidence ids must be unchanged by the replay. A kill must never add a replacement. Whether the re-check pass should rewrite a finding with a different payload at all stays open (it is not changed here).
71. **CCR-007 approved: `POL-FRD-001` goes into `RULE_CODES`** (owner: Nikhil, Mon 21 Dec 2026, evening). The rule is in the shipped policy file but missing from the contract list; the approval gate is unaffected. The change adds one id and a guard test that the policy file and `RULE_CODES` match in both directions. It is a contract change, so it is its own PR for Nikhil's review, done by Nikhil on Tue 22 Dec 2026.
72. **Item 41 gets a sibling code, `CHK_DOCUMENT_UNREAD`** (owner: Nikhil, Mon 21 Dec 2026, evening). A document that was uploaded but not read raises an OVERRIDABLE objection under `CHK_DOCUMENT_UNREAD`, with the CCR-008 mechanism. Reusing `CHK_SCAN_SIGNAL` would make the audit trail say "scan signal" for a document that was never read. A failed-parse document does get an objection, through item 41; until then it relies on the downstream blocks traced on 21 Dec, and the deck says PLANNED. Item 41 is not built before gate G4 unless CCR-008 lands early. The code name is fixed now so nobody invents another.
73. **Hardening 42 is fixed, not accepted** (owner: Nikhil, Mon 21 Dec 2026, evening). `lifecycle.begin_run` appends `CASE_STATUS_CHANGED` only when the status actually changes. It is an audit-trail defect and the audit trail is a selling point. Wed 23 Dec 2026, in `store/lifecycle.py`, tests first; then the strict xfail `test_the_audit_sequence_is_the_clean_one_plus_one_requeue` is flipped to a pass. Until then the xfail stays.
74. **Hardening 43: the Policy write logs nothing when the rows are identical** (owner: Nikhil, Mon 21 Dec 2026, evening). If the new Policy rows equal the stored rows, `write_policy_results` writes nothing and logs nothing. If they differ it replaces and logs `POLICY_RESULTS_REPLACED` as now; pass 2 after Structuring differs by design, so it still logs. Thu 24 Dec 2026, after item 42, tests first. The K5 to K8 strict xfail stays until then.
75. **CCR-008 split** (owner: Nikhil, Mon 21 Dec 2026, evening). Hansika does the scan-side output and the contract addition (a separate PR for Nikhil's review). Saket does the objection raising and the approval-gate behaviour. If neither answers on Mon evening, nothing changes: the Tue 22 Dec 12:00 check and the Wed 23 Dec 12:00 takeover rule stand. If only one replies, that person does their half and Nikhil takes the other. By Wed 23 Dec 12:00 any half without a PR is done by Nikhil.
76. **CCR-008 contract and rule merge back-to-back, one time** (owner: Nikhil, Mon 21 Dec 2026, evening). Hansika's #315 (contracts 1.4.0, `CHK_SCAN_SIGNAL` added to `OBJECTION_CODES`) and Saket's #310 (the rule that raises it) each fail on the other: #315 on the three `test_entry43` tests (T-CHL-30, 31, 32), #310 on the test that every code named in the challenger design is registered. Nikhil merges #315 first, then #310, back-to-back with admin rights, within a few minutes. The contract stays in its own PR (a Tier-1 change that Nikhil reviews, and it keeps Hansika's authorship). Conditions: before either merge, Nikhil confirms the red is exactly those tests and nothing else (anything else red means no merge); nobody else merges in between; right after the second merge, `checktip.sh` runs on the new tip and the result is reported. This is a one-time exception to the green-on-the-exact-head rule.
77. **K10 is fixed, not accepted: hardening item 44** (owner: Nikhil, Mon 21 Dec 2026, evening). A crash between Fraud's first pass and its re-check loop silently drops an overridable MEDIUM objection (`CHK_MISSING_MONTHS`) and the `TOTAL_INFLOW_ADJ` metric, and leaves `GST_BANK_MISMATCH` unrewritten, so a recovered run differs from a clean one and the replay promise breaks. Owner is Sathwik (Fraud and the loop). Cap: Thu 24 Dec 2026 12:00, after his chaos reviews. If it is not fixed by then it is written up as a known limit, marked PLANNED, with the strict xfail kept: "a crash between Fraud's two passes recovers with the first-pass result; re-run the case."
78. **Item 38(a) is Hansika's, without a prior proposal** (owner: Nikhil, Mon 21 Dec 2026, evening). Hansika adds `SCAN_NOT_COMPLETE:<doc_id>` to Intake's `missing` when a document's scan did not complete, tests first, by Wed 23 Dec 2026. Intake becoming INCONCLUSIVE blocks nothing by itself; the block comes from CCR-008's `CHK_SCAN_SIGNAL`. Conditions: A, B and C on the seeded path run no scan and their Intake output stays unchanged; the web view and the CAM render INCONCLUSIVE without breaking.
79. **W2-SK-08 and W3-SK-04 are not started now** (owner: Nikhil, Mon 21 Dec 2026, evening). Nikhil stays on CCR-007, items 42 and 43, the CCR-008 takeover and the chaos suite. Saket claims both in his 20:30 report. If he has not claimed them by Tue 22 Dec 2026 12:00, Nikhil takes W2-SK-08 first, then W3-SK-04. Both are first to be cut: if they are not merged by Wed 23 Dec 2026 18:00, the deck says PLANNED. W3-SK-02 and W3-SK-03 are not built (decision 63).
80. **#312 and #314 are superseded** (owner: Nikhil, Mon 21 Dec 2026, evening). They duplicate the merged #304 and #305. Saket ports only the tests that #304 and #305 do not already cover into one small tests-only PR, then closes #312 and #314 with a note that they are superseded by #304 and #305. The branches are kept, not deleted.
81. **W3-HK-06 (evidence router) is dropped** (owner: Nikhil, Mon 21 Dec 2026, night). `GET /api/v1/cases/{case_id}/evidence/{ev_id}` already exists in `api/routers/cases.py` (ruled on Tue 15 Dec, W3-RS-02) and returns the document, page, row, extraction source and the text excerpt, typed untrusted, which is what the evidence viewer needs. A separate `api/routers/evidence.py` is not built. Hansika's time goes to PR-B of R-HK-13 (the optional `bank_slot` on the create-upload request). Rishith's evidence viewer no longer waits for W3-HK-06.

## 2026-12-22 — Week 3 close rulings

82. **Hardening 45 is not built before G4: a brief database lock is a known limit** (owner: Nikhil, Tue 22 Dec 2026). A write lock held past one agent write's busy timeout ends the run (`AGENT_FAILED`, the job ends `SUCCEEDED`, nothing retries it) and an officer starts a new run. No retry is built before gate G4 (Fri 25 Dec 2026). It is a known limit, PLANNED, and the deck says "a brief database lock fails the run; start a new run". The chain verifies and no record is half-written (chaos K16). Item 45 in `HARDENING_LIST.md` stays as written; this entry is the ruling it asked for.
83. **Item 41: the CCR is drafted now, the objection is built after G4** (owner: Nikhil, Tue 22 Dec 2026). `docs/ccr/CCR-009_document_unread_objection.md` is the draft (status PROPOSED), with the code `CHK_DOCUMENT_UNREAD` fixed by entry 72. Nothing under `contracts/` changes in this PR. After G4, and once Nikhil has approved the CCR, the contract change goes in its own Tier 1 PR and the Challenger rule follows, tests first. Until then the deck says unread-document blocking is PLANNED.
84. **R-HK-09 is a known limit; nothing is built for it** (owner: Nikhil, Tue 22 Dec 2026). The password of an encrypted statement is verified at upload and never stored, so the later worker job cannot parse the statement. None of the three options in R-HK-09 is built (Hansika's recommended option, a decrypted working copy beside the original, stays the way to do it if it is ever built). The demo uses seeded documents, and the deck says analysing an encrypted upload is PLANNED.
85. **The demo runs on Rishith's laptop** (owner: Nikhil, Tue 22 Dec 2026). The browser check passed there on Mon 21 Dec 2026, 23:22 IST, on `integration` a83d055 (`spikes/rishith/demo_machine_check.ps1`, four parts, no failure; recorded in `docs/team/status/rishith.md`). If the demo ever moves to another machine, that script is run once on it first and the result recorded.
86. **Hansika's order: PR-B of R-HK-13 first, then classification and wiring** (owner: Nikhil, Tue 22 Dec 2026). PR-B (the optional slot fields on the upload request, the router change, the live slot provider, the `E-ING-012` refusal for an overlapping period) comes first. Then W3-HK-03 classification, and then its wiring: the live worker uses the classification result to run the existing parsers (GST-3B, financial statements, KYC, Udyam, bureau and loan application) on uploaded documents, and feeds the results to what the agents read, including the parsed identity reader from #297. A document that is not classified fails closed. Owner: Hansika; Nikhil reviews (Tier 1). No `contracts/` or `config/` change: if one turns out to be needed, work stops and it is reported first. Cap: Thu 24 Dec 2026, 12:00; what is not merged by then is PLANNED in the deck. Rishith's slot dropdowns (W3-RS-03) stay behind PR-B, as in his plan.
87. **Hardening 46: the upload document id covers the case; hardening 47 is a Week 4 fix** (owner: Nikhil, Tue 22 Dec 2026). The same file uploaded into a second case failed at finalise: `documents.doc_id` is a global primary key built from the file hash alone, and `INSERT OR IGNORE` dropped the second case's row. The id becomes `DOC-` plus the first 12 hex characters of `sha256(f"{case_id}:{digest}")`, upper case. No migration, no `contracts/` or `config/` change, evidence ids unchanged. Documents already in a database keep their old ids. Nikhil does it on `fix/nikhil-hardening-46-upload-doc-id`, tests first, and changes the assertions that pinned the old formula (T-UPL-40, T-UPL-48, T-UPL-70). Hardening 47 is recorded with it: re-uploading a file with a different bank slot silently keeps the first slot; the fix is in Week 4, and until then it is a known limit, PLANNED.
88. **Amends 86: what the wiring covers at the close of Week 3** (owner: Nikhil, Tue 22 Dec 2026). (a) GST-3B on upload stays PLANNED and fails closed: its converter needs a keyed GSTIN hash that does not exist before the J2 gate, and no interim hash is built. (b) The KYC subject stays `UNKNOWN`, so identity checks on an uploaded KYC are PLANNED and `KYC_MATCH` stays `MISSING_SOURCE`; the slot, the migration and the contract change come after G4 (hardening 48). (c) The bank parser runs when the officer's slot and the classifier's best guess are both `BANK_STATEMENT`, at any score (a real layout can score under 80); with any other slot, an `UNKNOWN` result or a different best guess the document fails closed, and the 80 and 20 rule stays for every other type. Financial statements, the application form, ITR and GSTR-1 stay PLANNED. The wiring PR is #374 (Hansika); it merges only after Rishith's rerun of the demo script on its head passes.
89. **`c4f942d` is promoted to `main` with one known chaos failure, a harness race** (owner: Nikhil, Tue 22 Dec 2026). On `c4f942d`: the full check passed (5396 passed, 0 failed, 91 deselected, 44:15; ruff, mypy on 260 files and import contracts clean) and the chaos suite gave 90 passed, 1 failed, 12 deselected (19:19). The failure is `test_k14_a_worker_that_lost_the_job_leaves_it_alone[fraud]` with `database is locked`: SIGSTOP can freeze the worker while a thread holds SQLite's write lock, so the sweeper in the harness cannot start its write transaction. It is a race in `tests/chaos/harness.py`, not a product bug; the same test alone passed (3 passed, 34 s). The fix, in the harness child script only (a write lock around the transaction and around the kill), goes in its own PR, and the tip is not promoted a second time for it.
90. **Financial statements and the loan application are wired; the bank slot dropdowns are built** (owner: Nikhil, Wed 23 Dec 2026). Amends 86 and 88. On Nikhil's order of Tue 22 Dec night, built in Nikhil's own session, not by Rishith or Hansika: (a) the upload screen asks for the four bank-slot values before a bank statement can be sent (#379, hardening 51 fixed); (b) an uploaded financial-statements document is parsed in the child, converted with its evidence rows and written (#380); (c) so is an uploaded loan application (#381). Neither (b) nor (c) needs a key, an officer-stated value or a contract change, so both were allowed by the order; no `contracts/`, `config/` or migration change. GST-3B (no interim GSTIN hash) and the KYC subject (UNKNOWN until after G4) stay PLANNED as in decision 88. End-to-end record (synthetic scenario A, real router, real store, real upload service, real worker; not tuned): `docs/demo/w3-e2e-upload/run_log.txt`. All six uploaded documents were classified by rule and parsed, and the case reached AWAITING_APPROVAL with grade INCONCLUSIVE and open objections, so it is not an approvable case. Known limits are hardening 53, 54 and 55.
91. **The look of the app is defined by the UI design guide v2** (owner: Nikhil, Wed 23 Dec 2026). Colours, fonts, sizes, icons, parts, screens and the light and dark themes are defined in `docs/architecture/web/Saakshya_UI_Design_Guide_v2.pdf`, saved in the repository on this date. The behaviour rules in `docs/architecture/web/web_design.md` (R1 to R12) still apply. No UI work is part of this entry.
92. **The "Step by step" screen shows what each agent did** (owner: Nikhil, Wed 23 Dec 2026). `GET /api/v1/cases/{case_id}/workflow` returns, for the current run, the documents, the state of the eight agents in graph order, Cash-Flow's monthly figures, the other metrics by agent, the score with its caps, and the messages between agents. It copies rows the agents already stored: it computes nothing, decides nothing, writes nothing and is not audited, like the case read. The screen is `/cases/{case_id}/steps`; it refreshes while a run is going, and it says when a prepared case's documents were loaded as data and not read from files. Files read so far come from `document_checkpoints`. No change under `contracts/`, `config/` or the migrations, no new package, and the decision page works as before. The case list also gets four counts, shown only when the page lists every case.
93. **The bank reader copes with common Indian column styles, and "How it works" explains the engine** (owner: Nikhil, Wed 23 Dec 2026).
    (a) The GENERIC bank profile also reads: more column labels; serial number and branch columns (not used); two-digit years and dates in words; `0.00` or `-` in the empty amount column; `(Cr)` and `(Dr)` after a balance; newest transaction first; an account number, a period and an opening balance in a bank's own words. The account number is cut to its last four digits inside the reader; two different numbers leave it empty and the statement is not taken. The balance check still judges every generic reading: one row that does not add up refuses the whole statement (E-ING-004). With no opening balance printed, at least five rows must follow the first and all add up, and one BALANCE issue (E-ING-010) makes the document PARTIAL. With no period printed, the first and last transaction dates are used. A named profile that shares its labels with another bank, and whose dates all fail, gives way to GENERIC. Tested on six styles drawn by us (`tests/ingestion/parsers/bank_styles.py`). No real bank's statement was used or seen, so this is not a claim about any bank's own files. Scanned statements are still refused.
    (b) `GET /api/v1/engine` (any signed-in role, no case data) returns the policy rules, the scorecard and the loan settings, loaded through the worker's own start-up check, so the screen `/engine` cannot describe other rules than the ones that decide. The same page says what each agent checks, how a case can end, and which documents are not ready for real files. Each step of a case has "How this agent works", with this case's result for every fraud check and objection. A check that could not run is shown as "Could not check", never as clean.
    (c) Correction to decision 92: without a review packet (a run still going, or a case with no loan proposal) the steps screen now says "Finished" for Fraud, Policy, Structuring, Challenger and Memo. Before, it said that nothing was found.
    No change under `contracts/`, `config/` or the migrations, and no new package.
94. **The screens explain themselves to a first-time reader, and the demo data is consistent** (owner: Nikhil, Thu 24 Dec 2026).
    (a) Documents. Six kinds are mandatory (bank statement, financial statements, KYC, Udyam, loan application, GSTR-3B) and three are optional (bureau report, ITR, GSTR-1). This was found by taking one document at a time out of the clean case and running the real agents (`tests/orchestrator/test_required_documents.py`). It is a description of what the rules already need, not a new rule: a run may still start without them. The case page, the Intake step, the upload page and "How it works" show the same list and counts.
    (b) View. `GET /api/v1/cases/{case_id}/documents/{doc_id}/pages/{page}` (any signed-in role) returns a PNG of one page, drawn in the locked child process. The file itself is never sent to a browser. With an evidence id, the bank row it cites is marked, only when the line at that position has the same words. Uploaded files come from the originals store and are checked against their hash; a demo case that was loaded as data has sample PDFs drawn from that data (`SAAKSHYA_SAMPLES_DIR`), and the screen calls them that.
    (c) Delete. `DELETE /api/v1/cases/{case_id}` (officer, admin) takes a case off every read. Nothing is deleted: rows, files and audit events stay. It is refused once anything was decided on the case, or while it is queued or running. Migration 0008 adds two nullable columns. The audit event is `CASE_STATUS_CHANGED` with subject `REMOVED`, because the action list is a frozen contract.
    (d) The case read has the last decision with its reason and the username; the audit list has the username and which decision was taken. Approve asks once more before it sends.
    (e) The memo names rules, findings and objections in words. When a hard objection is open it says that the loan is blocked and that the figures are not a recommendation. The checks of the memo writer are unchanged.
    (f) The live demo has three cases. Bank and GST figures of the two loaded ones are multiplied by five, so bank, GST, ITR and financial statements describe the same business; the grades, findings, rules and proposals stay the same (`tests/synthetic/test_demo.py`). Palmora Agro is a really uploaded case with no bank statement. The scenarios used by the tests are not changed.
    (g) Known: the Windows browser checks of Week 3 (`spikes/rishith/demo_machine_check.ps1` and the `browser_run_*` scripts it calls) look for the old words and for one click on Approve, so they fail on these screens. They are not updated yet.
    No change under `contracts/` or `config/`, and no new package.
95. **New screens, a side-by-side reader, and papers of another company** (owner: Nikhil, Thu 24 Dec 2026).
    (a) Uploaded GSTR-3B returns are read (amends 88 (a)). The full GSTIN never leaves the reader; `gstin_hash` is built from the case id and the masked number, so it is not a hash of a GSTIN. A KYC record in the KYC slot is claimed to be the applicant's (amends 88 (b)); Credit Risk still compares its name and PAN.
    (b) CCR-010: the GST return, the accounts and the bank statement carry the name they print. Another company's paper is a critical mismatch and blocks.
    (c) Amends 93 (a): in a statement of 30 rows or more where every row adds up but one place, the statement is read and that row is reported as `BALANCE_BREAK`. Before, the whole file was refused without a reason. Fewer rows, or two places, are still refused. A missing printed opening balance is a LOW note, not a failed extraction.
    (d) The payer or payee is read from the narration (`ingestion/normalize/counterparty.py`); a name a bank cut short is completed only when exactly one account holder of the case fits.
    (e) The circle search follows a hop paid in two or three pieces within three days, and it finds a later payment that fits when an earlier one does not. Honest trade can still look like a circle: 1, 3, 14 and 35 of 300 random three-way trades with 2, 4, 8 and 12 payments each way.
    (f) Documents are read side by side, each in its own locked process (`ingestion/ahead.py`), at most six at a time.
    (g) "Try to fool us" (`/try`, `POST /api/v1/lab/documents`, dev servers only): draws the papers of a made-up business with one trick in them. The browser uploads them like any file. The page compares what was planted with what the agents wrote, and shows a miss as a miss.
    (h) "Idea and code": `GET /api/v1/engine/code` returns the source of 19 named functions from the running modules. No case data.
    (i) "Ask about this case": `POST /api/v1/cases/{case_id}/questions`. It answers from stored results, or calculates with the kernel's own formulas. A local model is optional and OFF by default (`SAAKSHYA_ASSISTANT_MODEL`); each of its sentences must name its facts, and one with a number, a name or a "not" that the facts don't have is dropped. It can't change anything.
    (k) The three demo cases are PDF files sent through the real upload service (`spikes/rishith/seed_live_demo.py`); nothing is loaded as data any more. Palmora Agro ends with grade A once its bank statement is added.
    (j) The desk (`/desk`, `GET /api/v1/engine/desk`): counts of stored results and the last measurement (`docs/results/tricks.json`).

96. **24 December 2026: Cash flow answers Fraud in a message of its own.** Owner: Nikhil.
    (a) Fraud now asks Cash flow to count again whenever it flagged money that came back (a circle, a round trip, bounced payments). Before, it asked only if the bank also showed more sales than the GST return, so a case with a clear circle could end without one message between two agents.
    (b) Cash flow stores its answer as an `ANSWER` message to Fraud: the money in without the flagged payments, and with them. The id is fixed by the run and the question, so a replay adds nothing. A count that fails sends no answer; the error says so.
    (c) No grade, limit or loan changes because of this. The adjusted total is read by Fraud only, as before.
    (d) A clean case can still end with no message. That is correct: no agent had a question. We do not write messages for show.

97. **24 December 2026: three of the four known gaps in following money are closed or made visible.** Owner: Sathwik (rules), Nikhil (decision).
    (a) A circle where each company keeps a part is found: three parties or more, starting and ending at the applicant, each hop at least 80% of the one before and paid on within 15 days. It is `CIRCULAR_TRADING` with severity HIGH, not CRITICAL, because the amounts differ and a person must look.
    (b) One hop may be paid in four to eight pieces within 10 days (before: two or three within 3 days).
    (c) Fraud now asks Cash flow to leave out every piece of money that came back, not only the first.
    (d) With one account holder a circle can't be proven. `MULTIHOP_NOT_ASSESSABLE` now names up to three pairs of payments that may belong together and says whose statements to ask for. It stays MEDIUM: it is a question.
    (e) Not done, on purpose: comparing GST and bank by quarter with the 10% tolerance. It would show a bank credit that was made bigger with every balance corrected, but in our simulation it also flagged 32% to 79% of honest firms whose customers pay 30 to 90 days late. The comparison stays on the period of the return. A statement that comes straight from the bank is the real answer.
    False alarms are in `docs/results/known_misses.md`. No change under `contracts/` or `config/`.

98. **24 December 2026: officer's helpers. All are reads: they store nothing, decide nothing and send nothing.** Owner: Nikhil.
    (a) "Try to fool us" no longer tells the server what a file is. The browser sends the bare PDF to `POST /api/v1/uploads/identify`, which runs the same classifier and scanner as the agents (`ingestion/identify.py`), and the slot comes from that answer. A file it is not sure of is left out, never guessed. The normal upload page is unchanged: there the officer names the slot and the classifier checks it.
    (b) The same page takes somebody's own PDFs. Whose account a bank statement is comes from the name printed on it, and the officer can correct it. A statement in another name is still handed in as the applicant's when it is the only one, because that is the claim; the agents compare the names.
    (c) A bank statement counts as sure when no other type has a single cue, even at a low score: one bank style prints no title. Its own row by row balance check still decides whether it is read.
    (d) "Ask Saakshya" on every page (`assistant/desk.py`, `POST /api/v1/insight/questions`): lists and counts over the cases are worked out in code; lending rules come from the loaded policy by search, with rule number and clause; the rest is a short list of how-to answers. Orders are refused before anything is searched. The optional local model may word what was found, with the same check as in entry 95 (i).
    (e) Speaking: the browser turns speech into text. Where it can do that on the computer itself, it does; otherwise the screen says that the sound goes to the browser's own service before the microphone opens. Answers are read aloud only with a voice installed on the computer.
    (f) Tools tab: what-if sliders (the same sums as the question box), what to ask the owner, and a draft letter. The letter asks for papers and never says that a check found something, because that would warn a cheat (a test holds it to that).
    (g) The same company in two cases: only parties of a money circle are followed. It is shown as a reason to look. It changes no grade and blocks nothing.
    (h) "Try to change the history": one line is changed in a copy of the audit log in memory, once as it is and once with a fresh code. The last line with a fresh code is not found, and somebody who rewrites every later line on the server is not found either; the screen says so.
    (i) Two cases side by side (`/compare`), and a finished log can be played again, slowed down, in the stored order.
    Screens: a switched-off main button kept its text under the mouse; a page of a document scrolls again; "Nothing blocks" is no longer said while an objection is open. The decision box stays at the top of the right side; two sides are evened out only when they almost end on one line (`web/src/lib/useLevel.ts`). The black strip above the menu is gone; the line under the menu says on every signed-in screen that the demo businesses are made up and that a person decides.

99. **24 December 2026: two more real conversations between agents.** Owner: Nikhil.
    (a) Stress question. When the cover after the loan (POL-DSCR-001) passed but is close to its limit, the Challenger asks Structuring once: what is the cover with 10% less free cash in a year? Structuring works it out with the kernel's own formula and answers with the figure, the limit and whether it still holds. A figure that can't be worked out is said, never guessed.
    (b) Changed row. When Intake finds a bank row that does not add up, it tells Cash flow which row. Cash flow counts the money in with and without it and answers the Challenger. A row that is not in the applicant's own statement is said and the total is left alone.
    (c) What the talks do NOT change: the proposal and its hash, the grade, every rule result, every stored figure, every finding and every objection. Tests compare a run with the talk and a run without it. The two answers are for the officer to read; no agent decides anything from them.
    (d) The agents still can't read stored messages. The graph passes the ids in `inputs_ref`, with the Challenger's round number, so it asks in its first round only. The stress question sends the run back to Structuring once, so Policy pass 2 and the Challenger run a second time.
    (e) Every id is fixed by the run and the question, so a replay or a restart after a crash adds nothing. A message that can't be written is an error on the agent's output (`MESSAGE_NOT_WRITTEN`) and never fails the agent.
    (f) Cases without a close cover or a changed row have no such message, as in entry 96 (d).
    No change under `contracts/` or `config/`.

100. **25 December 2026: a changed bank statement stops the loan.** Owner: Nikhil.
    (a) When a `BALANCE_BREAK` names a row of the applicant's own bank statement, the Challenger's objection is HARD. Nobody can answer it away; the server refuses an approval. The officer can reject, or send the case back for a fresh statement.
    (b) It stays an ordinary objection when no row is named (a missing opening balance), when the row belongs to another company's statement, or when a row just before it could not be read: the balance then breaks without any change.
    (c) Two statements of the same account and period: the first one read stays, as in decision 61, but one with a row that does not add up is now read last. So a fresh statement takes its place, whichever was uploaded first.
    (d) The grade does not change. No new rule and no change under `contracts/` or `config/`. The words on the case page, the memo and the chat say that the statement can't be trusted. The letter to the customer only asks for a new statement.
    (e) A hidden sentence is still an ordinary objection unless its finding is CRITICAL: the officer sees it, answers it and decides.

101. **25 December 2026: a bank statement used in two cases gives a warning, and blocks nothing.** Owner: Nikhil. Built by Hansika.
    (a) When another case already holds the same bank statement, the Tools tab shows a warning that names that case. It is found by the same file (`documents.sha256`), or by the same statement saved again as another file: last four digits, bank, period and the first and last five rows all equal. A statement with fewer than six rows is matched by file only.
    (b) It is a read (`api/reuse_view.py`, the `reuse` list of `GET /api/v1/insight/cases/{case_id}/brief`). It changes no grade, no finding, no objection and no decision, and it blocks nothing. The existing `DOC_DUPLICATE` (INFO) is not touched, because a new code needs `contracts/`.
    (c) Why only a warning: an honest customer can send the same statement twice (a repeat application, or an owner with two businesses in one account). A hard stop would punish that, and a person can ask the owner why. The officer sees the case and decides.
    (d) Access is by role, as everywhere: any officer, analyst or admin can open any live case, so the warning names any live case on the list. A removed case is never named, so removing the first case removes the warning.
    (e) Not found, on purpose or for now: a repeat with a number changed in the first or last five rows, or with another bank, period or last four digits. They are in `docs/results/known_misses.md`. A change in the middle of the statement is still found.
    (f) The three demo businesses no longer share a statement: Meruva Textiles and Talari Traders keep seed 1 (Talari uses scenario B), Palmora Agro uses seed 2 and Vemora Prints seed 3 (`spikes/rishith/seed_live_demo.py`, `demo_live_files.py`). A test with real files through the upload and the worker holds them to no warning and grade A, and holds the same file in two cases to a warning in both.
    No change under `contracts/` or `config/`.

102. **25 December 2026: the chat answers what was asked, or says that it has no answer.** Owner: Nikhil.
    (a) Saket's test: 12 of 25 new questions right, and 8 answered with something else. A true sentence about another thing is worse than no answer, because the officer may take it for the answer.
    (b) Before an answer goes out, its topic is compared with the topic of the question (`assistant/subjects.py`). A question can name a cover, a payer, a PAN, a date, a count, an owner and so on; at least half of the topics it names must be in the answer. A thing that no paper, rule or help text of this app holds (a phone number, employees, a court case) must be named in the answer itself. If not, the chat says "I don't have an answer to that" and offers three questions that work.
    (c) New answers over all cases, all from stored figures: any figure of the policy with a limit ("credit score below 650"), who decided what and when, which papers are missing, GST gaps with their size, which cases can be approved now, and how long an analysis took here. An empty list says so.
    (d) New answers for one case: a figure with its limit and the distance, companies in the same money circle (and that the papers do not say who owns them), payer names that may be one party, and the worst finding first.
    (e) Fixed texts, each checked against the code: hard and soft rules, why a person decides, what each agent does, how they talk to each other, what an approval does, and what is compared between two cases. **A PAN, a phone number and an address are not compared between cases**, and the chat says that.
    (f) The effect of a figure on the grade is read from the score card and the policy. It is the rule, never a guess about one case.
    (g) Orders are still refused, now also as a favour and in more Telugu and Hindi words. "Who approved" in Telugu is a question again.
    (h) Everybody who can open the cases gets the same answers: the name of the person who decided is already on the case page for every role. No question, name or amount goes into a log line.
    (i) It stays a word search with patterns, not a model. New wordings can still miss. The scores are in `docs/results/chat_questions.md`.
    No change under `contracts/`, `config/` or `web/`, and no new package.

103. **26 December 2026: a register of approved loans, a memo to print, the case of falling sales, and more code for the admin.** Owner: Nikhil.
    - **Technical pages are for the admin only.** Officers and analysts do not see them, and the server refuses them too.
    - **The register** (page "Sanctions") lists every approved loan with the fingerprint of the memo that was signed. Each time it is opened, the fingerprint is worked out again and compared. It is a list and moves no money. A case with a decision cannot be hidden from the case list, so an approved loan can always be opened from the register.
    - **The printed memo** says on page 1 whether a person has decided. Sources are numbered. A long row of sources is joined to one line per paper, except for a fraud finding: there every row is named.
    - **Falling sales:** the officer sees by how much sales may fall before the cover goes below 1.25. The average month is taken from sales without the money that Fraud named. An average over fewer than 12 months is allowed, and the screen says so. The answer is rounded down to full percent and is a calculation, not a forecast: costs are held at today's level, so every rupee of lost sales counts as a lost rupee of free cash. That is the strict reading.
    - **"Idea and code"** now has 72 pieces: 7 or 8 for each of the eight agents, 7 for the officer's step, 8 for the system. The code is read from the running modules. A test finds the lines of every note, and another works out every example with the real function.

104. **26 December 2026: what would make a case a yes, and the first page by urgency.** Owner: Nikhil.
    - **"What would make this a yes?"** is a box on the Tools tab, only for a person who can decide and only while the case is open. The server refuses it to the analyst. It is never in a letter, a message to the customer or the printed memo, because it would teach a cheat what to change. A test holds the box against the letters of ten recorded cases.
    - Each rule, objection and serious finding has one fixed sentence: what it is, what would settle it, and who has to act. A test goes through the lists of codes, so a new rule without a sentence is found. An unknown code gets a general sentence and counts as not settled by a paper.
    - **The grade is worked out again by the real scoring function**, with one cap taken away. When two caps hold the grade, "without it" shows the next cap, and one more line shows the grade without both. If the stored facts do not give the stored grade again, the box leaves this sum out.
    - "Then" is given only when papers or answers can settle the case. After a finding such as money in a circle there is no "then": no paper alone takes it away.
    - A fact that is not known is called "not known", not bad.
    - **The first page** has four groups: stuck, ready, needs answers, blocked. In a group the case that waits longest is first. An analysis that is still running, a decided case and a case that was sent back are not counted, because they need nobody now. A draft with missing papers counts as stuck. The chat keeps its own order ("the clearest first").

105. **26 December 2026: more than the bank statement is compared between cases.** Owner: Nikhil (widens decision 101).
    - **What is compared:** the same file, for every kind of paper; a bank statement, Udyam certificate, GST return or financial statements saved again; the PAN of the applicant on any paper; and the branch with the last four digits of an account.
    - The same account is only a **maybe**, and the screen says so: the full number is not stored. It needs the same IFSC and the same four digits, and only accounts of the applicants are compared with each other.
    - The stored hashes of the account number and the GSTIN hold the case number inside, so they can never match between two cases. They are not used here and were not changed.
    - A GST return is compared by the company name printed on it and its months, because its GSTIN is stored only as such a hash. An income tax return has no name on it, so there only the same file counts.
    - **The same business with a second case** (same name, same PAN) gets one calm line instead of a warning. The name is the one the officer wrote, because a swapped paper brings the name of the other company with it.
    - A PAN is shown masked. All cases are read once for each request.
    - **The made-up data was wrong, not the check:** Meruva and Talari had one PAN and one Udyam number, and every business of the "Try to fool us" page had the same PAN, Udyam number and account end. Each made-up business now has numbers of its own, made from its name. An old demo database still shows the warning between Meruva and Talari; a new demo does not.

106. **26 December 2026: the officer can tell the customer the decision by e-mail.** Owner: Nikhil.
    - **One place for letters.** The box "Tell the customer" is on the case page after a decision, and also when a case waits for papers. The draft letter of the Tools tab moved into it. The list of papers no longer names the other companies of a money circle: the officer still asks about them by name, the customer does not read them.
    - **Fixed sentences** in English, Telugu and Hindi (`assistant/letters/`). No model writes them. A draft never says fraud, circle, a grade, a rule or how something was found; one test for each language and decision runs over all finding and rule codes. A native speaker has not read the Telugu and the Hindi yet.
    - **The reason of a rejection** is one of 11 sentences, picked from what blocked the case. The officer's own reason is never copied into it. The officer may pick another one and may change every word.
    - **Nothing is sent by itself.** Send, then "Yes, send it". Only to addresses in `SAAKSHYA_MAIL_ALLOWED`; an empty list means nobody. (Widened by decision 114.)
    - **Once.** The message is stored as "sending" before the mail server is called. A double click, a reload or a crash sends nothing twice. When the line breaks after the text was handed over, the screen says that nobody knows; we never claim a mail that we can't prove.
    - **The address** is in a table of its own. It is not in a contract, a log, the audit trail or a chat answer. An analyst reads what was sent, with a masked address, and can't send; the server refuses it too.
    - **The settings** are read from a file outside the repository that only its owner can read. If others can read it, it is not used.
    - The audit trail gets `CUSTOMER_MESSAGE_SENT` (CCR-011), without the text and the address, and only for a mail that the server took.
    - Not done: attachments, a reply, a delivery receipt. "Sent" means that the mail server took it, not that somebody read it.

107. **26 December 2026: two helpers with names, and a careful door to an online model.** Owner: Nikhil.
    - **Hetu, "The reason"**, answers about one case. A "why" has four short parts: what it is, the proof, why it matters, what can be done. After an answer it offers the next questions. A short question such as "on what day was that" is read together with the question before. If it is not clear what is meant, it asks back. The plus and minus of the bank rows in the chat were wrong (always minus) and are right now.
    - **Sarathi, "Your guide"**, is on every page. It explains the pages, the buttons, words of lending, and how to say something politely. The starting questions fit the page. These texts are fixed. A limit of ours is never written in them; it is read from the policy. About one case it answers as Hetu does, and says so.
    - **An order is refused first**, before anything else is looked at.
    - **Wider answers** come from an online model, only when Sarathi has no answer, a key is set up and the admin has not switched it off. Marked: "General answer from an online model. Not from your cases. Check it before you use it."
    - **What is about a customer stays here.** The server checks the question against all names in the store (also with a typing mistake or with spaces between the letters), amounts, long numbers, codes, addresses and other alphabets. In doubt it stays. So a harmless question with a word like "lakh" gets no wider answer: that is the price.
    - **Known gap:** a first name of a person who is in no case ("ramesh is angry"), written small and without Mr or Mrs, is not seen as a name and can go out. (Mostly closed by decision 111.)
    - **What comes back is checked too:** empty, long or rude answers, a word about approving or rejecting, one of our rules with a number, or a name we know: then our own answer comes instead.
    - 8 seconds for the first model, then the spare, then our own answer. At most 10 online questions a minute and 80 a day. No question, answer or key is logged.
    - Hetu, the agents and all checks still work without internet.
    No change under `contracts/` or `config/`, and no new package.

108. **26 December 2026: a case that ran again says first what changed.** Owner: Nikhil.
    - **The box "What changed since run 1"** is on top of the Summary tab as soon as two runs have a result. One sentence first: the problem is gone, still the same problem, something new came up, or it could not be checked again. Then a short table with only what differs, before on the left and now on the right. Then who sent the case back, and why. Every role reads it (`GET /api/v1/insight/cases/{case_id}/changes`).
    - **It only reads.** Both runs come from the store; nothing in the old run is touched. With three runs the last two with a result are compared, and a run that stopped is named.
    - **A problem is the same when its kind is the same.** A new file gives its rows new numbers, so rows are compared by day, name and amount.
    - **"Gone" is said only when the check could be made again.** A paper that is missing now, a statement about other days or another account, or a part of the analysis that did not finish: then it says "Not checked". That is no improvement.
    - **Found on the way, older than this part:** a bank statement was stored once for each case, not for each run (`bank_statements`, key without the run). When a case was sent back for any other paper and the statement stayed the same, the second run found no statement and asked for papers. No case could be finished that way. Repaired in the store (migration 0011).
    No change under `contracts/` or `config/`, and no new package.

109. **26 December 2026: two views of falling sales, in place of the strict one in decision 103.** Owner: Nikhil.
    - **The main view: the costs fall with the sales.** Free cash then falls by the same percent as the sales. The slider, the cover and the bar use this view, and the Challenger asks the same question: at 10% both give the same cover.
    - **The strict view stands below it, always:** no cost falls at all, so every lost rupee of sales is missing. The truth lies between the two, and the screen says so.
    - The strict view alone said "breaks at 4%" for a healthy business. That frightens an officer for no reason.
    - Money that Fraud named stays out of the sales. If the bank shows less sales in a year than the free cash on paper, there is no strict number, and the screen says why.

110. **26 December 2026: the document number never decides which of two bank statements is read.** Owner: Nikhil.
    - Decision 100 (c) said which of two statements for the same account and period is read when one has a changed row. When both or neither had one, the lower document id won. The id holds the random case number, so it was a coin toss: a new statement could lose to the old one by chance. Found by a check on GitHub that failed once and passed before.
    - Now the order of the uploads decides. If both have a row that does not add up, the one uploaded last is read. If both are fine, the one uploaded first stays and the second is refused (decision 61). One with such a row still goes last, so a changed copy can't push out a good one. The other file is refused and named, as before.

111. **26 December 2026: Sarathi knows its own app, and keeps more names at home.** Owner: Nikhil.
    - **Answers of our own, without the internet:** how to send a letter, print the memo or reject politely, where the data goes, what happens without the internet, whom to call first (the first line of the Desk), who made the app. "How many loans did we approve" gives the number and the sum of the register; "total amount asked by all" gives the sum of the Desk.
    - **More questions stay on this computer:** one that holds a common Indian first name or surname (a list of about 700 in `assistant/names.py`, no new package), and one with an unknown word after "my customer", "our client" or "the borrower". This closes most of the gap in decision 107.
    - **Known gap, smaller now:** a rare name that stands alone, or an unusual spelling, can still be missed and go out. Names that are everyday English words, such as Rose or Joy, are left out of the list on purpose. The price of the list: a harmless question with a famous name in it gets no wider answer.
    - **An analyst sees no button that the server would refuse:** no decision, no answer to an objection, no new case on the Desk, no trick page. It says "An officer decides this case." The server refuses as before.
    - **The printed memo:** sources in three columns, no text under 8 pt, covers with two digits rounded down, money without empty paise.
    No change under `contracts/` or `config/`, and no new package.

112. **26 December 2026: a help card answers only a question about the app.** Owner: Nikhil.
    - A word in common was enough before. "Why do banks ask for so many papers" got the upload page, because both speak of papers.
    - Now each help text names what a question must be about (`_ABOUT` in `assistant/desk.py`). A rule answers only when the question holds a word that is more than everyday shop talk. Every other question gets "I don't have an answer", and may then go to the online model as before, never with a customer in it.
    - The old question sets, with the old and the new code, are in `docs/results/chat_questions.md`.
    - **An analyst may create a case and start a run.** The API design says so (section on roles). The screen hides "New case" from an analyst; the server allows it. Looked at again and left as it is.
    - **A GST return or KYC record that is sent twice:** looked at, not changed. See `docs/results/known_misses.md`.
    No change under `contracts/` or `config/`, and no new package.
113. **26 December 2026: an analyst can only look, and a case with two papers of one kind says so.** Owner: Nikhil.
    - **Analyst:** the server refuses an analyst who creates a case or starts a run (`403 E-AUTH-003`). Uploading, answering, deciding, deleting and writing to the customer were refused before. An analyst still reads every case and asks questions. This replaces the point about the analyst in decision 112 and closes question 6 of `api_design.md`.
    - One test reads the list of addresses from the app itself, so a new action that forgets the rule makes it fail.
    - **Two KYC records, or two GST returns for the same months:** the app uses neither, as before, and the case stays blocked. The case page now says this in one sentence and asks for a new case. Both papers stay visible.
    - **Not built:** replacing a paper. It would say whose identity counts, so it stays a decision of its own.
    - **Upload questions in the chat:** "where do I upload the GST return" now says how to upload. Before, the chat listed cases with a GST problem.
    - One new field in the review answer, `two_papers`. No change under `contracts/` or `config/`, and no new package.

114. **27 December 2026: a mail can go to any address, when the settings file says so.** Owner: Nikhil (widens decision 106).
    - `SAAKSHYA_MAIL_ALLOWED=*`, alone or in the list, means any valid address. Without the `*` only the listed addresses get a mail, as before, and an empty list means nobody. A pattern such as `*@business.example` means nothing.
    - **The mail says what it is.** To an address that is not in the list by name, the last line is "This is a student demo with made-up data. It is not a real loan decision." The server adds it, so the officer can't leave it out. The box shows it before the second yes, and the stored message holds it too. It is in English in every language.
    - **Kept as it was:** only an officer or admin sends, only after a decision or when papers are missing, after a second yes, once, with a line in the audit trail that holds no address. A line break in the address or the subject is refused.
    - **The price:** with the `*` a typing mistake can reach a stranger. The officer sees the address in the question before the mail goes out.
    - Tried with a stand-in mail server only.
    - Two answers of the API have a new field, `added_line`. No change under `contracts/` or `config/`, and no new package.

115. **27 December 2026: the screen starts no analysis without a loan application.** Owner: Nikhil.
    - The agreement of 8 December (R-RS-04) stays: the worker does not hold a case without a loan. Such a case ended at an officer who could do nothing with it. Now the screen prevents it.
    - Start analysis on the upload page, "Run the analysis again" on the case page, and "Start the agents" for your own files on the page "Try to fool us" stay off until a loan application is there, and say why. Other missing papers behave as before.
    - A case that is already stuck says to make a new case with the loan application.
    - Only the screen changed. A request sent to the server by hand still starts such a run.

116. **27 December 2026: whoever opened a case cannot approve it.** Owner: Nikhil.
    - A second person has to approve, also when an admin opened the case. The server checks it in the same step as the decision and writes the refusal to the audit trail. The code is `E-DEC-008` (contracts 1.7.0, CCR-012).
    - Reject and Send back stay open to the person who opened the case.
    - The demo has a second officer, `officer2`. The ready-made cases belong to the setup program, so either officer can approve them.
    - PLANNED: the person who answered an objection can still approve the case. One person with two accounts is not found.

117. **27 December 2026: a checkpoint of the audit trail, and a backup that checks itself.** Owner: Nikhil.
    - The audit trail alone does not show that its last lines were cut off, or that somebody wrote all of it again. A checkpoint (the number of lines, the last hash and the time) that is kept in another place shows both.
    - It protects only what was written before the checkpoint, and only if the checkpoint is kept away from the database.
    - `scripts/backup.py` copies the database and the papers while the app runs, and a restore checks every file, the database and the trail. A copy on the same laptop is not disaster recovery. See `docs/runbooks/backup.md`.

118. **28 December 2026: the API and the worker start again after a crash, and the Desk is read one at a time.** Owner: Nikhil.
    - Docker starts them again after a crash, five times at most, and never after a stop. A test killed both during an analysis and during an approval: no case looked finished too early and there was one decision.
    - The case list reads only its page. The Desk waits for its turn, because ten at once were 20 times slower than ten in a row.
    - Measured on one laptop with 1, 10, 25 and 50 users. The numbers and what they do not show are in `docs/results/load_test.md`.

119. **28 December 2026: the papers and the answers of a case cannot change unseen.** Owner: Nikhil.
    - A paper that arrives after an analysis was started is refused (`E-API-008`), also when the analysis starts while the file is still being checked.
    - An objection is answered once. Of two answers at the same moment the first one stays, and a decided case takes no answer.
    - Before an approval the server compares every uploaded file with its fingerprint. A changed or missing file stops the approval (`E-UPL-006`), and the refusal is in the audit trail. Reject and Send back stay possible. Demo cases that were loaded without files are not affected.
    - A crash writes only the type of the error and the place in the code to the log. Before, it could also write names, amounts and passwords that were in use at that moment.

120. **28 December 2026: a case report that can be printed and kept.** Owner: Nikhil.
    - One paper with the papers and their fingerprints, the policy, the proposal and memo codes, the objections with their answers, who opened and who decided, and the state of the audit trail. It is made from what is stored and changes nothing.
    - Only an officer or an admin can open it, because it shows the state of the whole audit trail.
    - Every report also says what it does not prove.
    - PLANNED: the report itself is not signed. Somebody can change a printed or saved copy; the codes on it have to be compared with the system.

121. **31 December 2026: an edited copy of a bank statement of another case gives a warning too.** Owner: Nikhil. Built by Hansika.
    - Decision 101 found a statement saved again only when the period and the first and last five rows with their balances were equal. An edited copy that still adds up was missed: one amount changed with every balance after it moved, a row left out, a number changed in the first or last rows, or another period.
    - New match `NEARLY_SAME` (`api/reuse_view.py`): the same bank and last four digits, at least ten rows in each statement, and at least 90% of the rows of the longer one have the same date, direction and amount in the other. Each row is paired once. Narrations, balances and the period are not compared. The warning says how many rows are the same, as "13 of 14".
    - A warning only, as in decision 101: no grade, finding, objection or decision changes, and it blocks nothing. The same business with a second case stays one calm line.
    - The same file and the same statement saved again still come first, so an exact copy is said as before. For the same bank statement `NEARLY_SAME` comes before `SAME_ACCOUNT`, because one paper is said once, the strongest first.
    - Checked: 50 different made-up statements are not nearly the same, even with the bank and the last four digits left out.
    - Not found: a copy with more than a tenth of its rows changed, or with another bank or last four digits (`docs/results/known_misses.md`).
    No change under `contracts/` or `config/`.
