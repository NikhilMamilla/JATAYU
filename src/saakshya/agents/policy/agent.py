"""Agent 5: Policy & Compliance. Real engine, two passes, findings.

What really runs: `make_run(bundle)` builds the agent. It judges every rule of the pinned policy and stores one result each.
Who calls it: `orchestrator/graph.py` (`_resolve`), once per run, with the policy bundle pinned for that run.
Why `IS_STUB = True` stays: the registry's default `run` is only a fallback that does no work; the graph never uses it.

Owner: Saket
Allowed imports: contracts, kernel, ports
Status: `make_run(bundle)` is REAL for both passes. The default `run` (what the registry finds) is the honest
stub, so `IS_STUB` stays True; a marker test pins that.

Pass 1 (no proposal in the run yet) evaluates the PRE_STRUCTURING rules against facts built from the
store (`case_facts`). Pass 2 (a proposal exists) evaluates only the PROPOSAL-stage rules
(`POL-AMT-001`, `POL-TEN-001`, `POL-DSCR-001`) against the proposal and its `DSCR_PROFORMA` metric.
Each pass writes one contract `PolicyResult` per rule it judged. A second write of the same rule
replaces it (store rule, contracts 1.0.0), so pass 2 never touches pass 1 rows and the latest pass 2
wins.

Findings (decisions D4): one deterministic finding per rule that did not PASS (`POLICY_HARD_FAIL`,
`POLICY_SOFT_FAIL`, `POLICY_UNKNOWN_FACT`), and `NO_FEASIBLE_STRUCTURE` when the proposal says no
structure is feasible. A rule that later passes supersedes its earlier finding. The findings are
also returned in `AgentOutput.findings`: that is the exceptions list for the officer.

`AgentContext` does not carry the policy bundle, so the default `run` reports INCONCLUSIVE with
`POLICY_BUNDLE_NOT_WIRED` instead of guessing or reading a file (agents do no file I/O). The graph builds the
real function with `make_run(bundle)` whenever it has a bundle, which every real run does.

Never raises. Never uses `ctx.llm`. Error messages carry the exception class only, never values.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from datetime import timedelta
from typing import Final

from saakshya.agents.policy.case_facts import build_pre_structuring_facts, build_proposal_facts
from saakshya.contracts.agent_io import AgentContext, AgentError, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus, FactBasis, ObjectionStatus, Severity
from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import parse_ev_id
from saakshya.contracts.ports import AgentFn
from saakshya.contracts.proposal import LoanProposal
from saakshya.kernel.policy import PolicyBundle, evaluate
from saakshya.kernel.policy.contract_adapter import to_contract_results
from saakshya.kernel.policy.schema import Outcome, PolicyResult, PolicyRule, PolicyStage

IS_STUB: Final = True
AGENT: Final = AgentName.POLICY
MISSING_BUNDLE: Final = "POLICY_BUNDLE_NOT_WIRED"
MISSING_PROPOSAL_STAGE: Final = "PROPOSAL_STAGE_RULES"
NO_REASON_UNKNOWN: Final = "FACT_UNKNOWN"
NO_REASON_NO_EVIDENCE: Final = "RULE_INPUT_HAS_NO_EVIDENCE"
NO_REASON_NONE_FEASIBLE: Final = "NO_FEASIBLE_STRUCTURE"
FINDING_EV_IDS_CAP: Final = 60
"""`Finding.ev_ids` allows at most 60 ids (contracts/findings.py). Fraud and Intake cut theirs the same way."""
ERROR_INTERNAL: Final = "POLICY_INTERNAL"
ERROR_HASH_MISMATCH: Final = "POLICY_HASH_MISMATCH"
ERROR_BAD_STAGE: Final = "POLICY_BAD_STAGE"
INPUT_STAGE_KEY: Final = "stage"
"""`AgentInput.inputs_ref` key the graph uses to pass the stage (decision 47 d)."""


def _output(
    inp: AgentInput,
    started_ms: int,
    status: AgentStatus,
    *,
    missing: tuple[str, ...] = (),
    errors: tuple[AgentError, ...] = (),
) -> AgentOutput:
    return AgentOutput(
        case_id=inp.case_id,
        run_id=inp.run_id,
        agent=AGENT,
        status=status,
        missing=missing,
        errors=errors,
        duration_ms=max(0, started_ms),
    )


def _finding_id(case_id: str, run_no: int, key: str) -> str:
    """Deterministic: the same case, run and rule (or code) always give the same id."""
    digest = hashlib.sha256(f"{case_id}|{run_no}|{key}".encode()).hexdigest()
    return f"FND-{digest[:16]}"


def _finding_ev_ids(ev_ids: tuple[str, ...]) -> tuple[str, ...]:
    """The ids a finding carries: at most 60, without doubles, in the order they came in. A rule that
    looks at 800 payments still cites a few of them. Up to 60 ids the list is returned as given. When
    it must be cut and the first 60 hold no transaction or field id (kind T or F) while a later one
    does, the last of the 60 gives its place to the first T or F id, because the basis CONTRADICTION
    depends on one. The stored rule result is not touched: it keeps all its ids."""
    if len(ev_ids) <= FINDING_EV_IDS_CAP:
        return ev_ids
    unique = tuple(dict.fromkeys(ev_ids))
    kept = unique[:FINDING_EV_IDS_CAP]
    if not any(parse_ev_id(e).kind in ("T", "F") for e in kept):
        first = next((e for e in unique if parse_ev_id(e).kind in ("T", "F")), None)
        if first is not None:
            kept = (*kept[: FINDING_EV_IDS_CAP - 1], first)
    return kept


def _policy_finding(
    result: PolicyResult, rule: PolicyRule, case_id: str, run_no: int
) -> Finding | None:
    """The finding for one rule result, or None for a PASS. HARD UNKNOWN blocks like a FAIL and
    keeps the rule's severity; a SOFT UNKNOWN is LOW. Basis follows decision D4: CONTRADICTION when
    the rule cites a transaction or field id, else MISSING with a reason."""
    if result.outcome is Outcome.PASS:
        return None
    hard = rule.kind.value == "HARD"
    ev_ids = tuple(result.input_ev_ids)
    has_evidence = any(parse_ev_id(e).kind in ("T", "F") for e in ev_ids)
    params: dict[str, str | int | bool]
    if result.outcome is Outcome.UNKNOWN:
        code = "POLICY_UNKNOWN_FACT"
        severity = Severity(rule.severity_on_fail.value) if hard else Severity.LOW
        params = {"fact_code": rule.fact_code, "rule_id": rule.rule_id}
        summary = f"Rule {rule.rule_id} could not be judged: the fact {rule.fact_code} is unknown."
        reason = NO_REASON_UNKNOWN
    else:
        code = "POLICY_HARD_FAIL" if hard else "POLICY_SOFT_FAIL"
        severity = Severity(rule.severity_on_fail.value)
        params = {"rule_id": rule.rule_id, "clause_ref": rule.clause_ref}
        summary = f"Rule {rule.rule_id} ({rule.clause_ref}) failed."
        reason = NO_REASON_NO_EVIDENCE
    if result.outcome is Outcome.FAIL and has_evidence:
        basis = FactBasis.CONTRADICTION
    else:
        basis = FactBasis.MISSING
        params = {**params, "no_txn_reason": reason}
    return Finding(
        finding_id=_finding_id(case_id, run_no, f"RULE|{rule.rule_id}"),
        code=code,
        severity=severity,
        basis=basis,
        agent=AGENT,
        run_no=run_no,
        summary=summary,
        params=params,
        ev_ids=_finding_ev_ids(ev_ids) if basis is not FactBasis.MISSING else (),
    )


def _supersede(existing: Finding) -> Finding:
    return existing.model_copy(update={"status": ObjectionStatus.SUPERSEDED})


def run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
    """Default `AgentFn`: the bundle is not wired, so nothing is evaluated or written."""
    del ctx
    return AgentOutput(
        case_id=inp.case_id,
        run_id=inp.run_id,
        agent=AGENT,
        status=AgentStatus.INCONCLUSIVE,
        missing=(MISSING_BUNDLE,),
        duration_ms=0,
    )


def make_run(bundle: PolicyBundle) -> AgentFn:
    """An `AgentFn` closed over one validated bundle. Refuses to run if the run is pinned to a
    different `policy_hash` (fail closed). The graph passes the stage in `inputs_ref["stage"]`
    (`PRE_STRUCTURING` or `PROPOSAL`); an unknown value fails the call. Without the key (a direct
    call) the stage comes from the store: no proposal means pass 1, a proposal means pass 2.
    After a Fraud re-route the old proposal is still stored, so the graph must pass the stage."""
    rules = {r.rule_id: r for r in bundle.rules}

    def _run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
        started = ctx.clock.now()

        def elapsed_ms() -> int:
            return (ctx.clock.now() - started) // timedelta(milliseconds=1)

        if inp.policy_hash != bundle.policy_hash:
            error = AgentError(code=ERROR_HASH_MISMATCH, message="policy hash", retryable=False)
            return _output(inp, elapsed_ms(), AgentStatus.FAILED, errors=(error,))
        try:
            proposals = ctx.case.proposals()
            stage_ref = inp.inputs_ref.get(INPUT_STAGE_KEY)
            if stage_ref is None:
                stage = PolicyStage.PROPOSAL if proposals else PolicyStage.PRE_STRUCTURING
            elif stage_ref in PolicyStage:
                stage = PolicyStage(stage_ref)
            else:
                error = AgentError(code=ERROR_BAD_STAGE, message="stage", retryable=False)
                return _output(inp, elapsed_ms(), AgentStatus.FAILED, errors=(error,))
            if stage is PolicyStage.PROPOSAL:
                facts, ev_ids = build_proposal_facts(ctx.case)
            else:
                facts, ev_ids = build_pre_structuring_facts(
                    ctx.case, inp.case_id, inp.run_no, started.date(), bundle.sector_map
                )
            results = evaluate(bundle, facts, ev_ids, stage)
            ctx.out.write_policy_results(to_contract_results(results))
            findings = _write_findings(
                ctx, inp, rules, results, proposals if stage is PolicyStage.PROPOSAL else ()
            )
        except Exception as exc:  # the agent must never raise
            error = AgentError(code=ERROR_INTERNAL, message=type(exc).__name__, retryable=True)
            return _output(inp, elapsed_ms(), AgentStatus.FAILED, errors=(error,))
        missing = (MISSING_PROPOSAL_STAGE,) if stage is PolicyStage.PRE_STRUCTURING else ()
        return AgentOutput(
            case_id=inp.case_id,
            run_id=inp.run_id,
            agent=AGENT,
            status=AgentStatus.OK,
            findings=findings,
            missing=missing,
            duration_ms=max(0, elapsed_ms()),
        )

    return _run


def _write_findings(
    ctx: AgentContext,
    inp: AgentInput,
    rules: dict[str, PolicyRule],
    results: Sequence[PolicyResult],
    proposals: tuple[LoanProposal, ...],
) -> tuple[Finding, ...]:
    """Write one finding per rule that did not PASS, supersede the finding of a rule that now
    passes, and add `NO_FEASIBLE_STRUCTURE` when the proposal says nothing is feasible."""
    existing = {f.finding_id: f for f in ctx.case.findings() if f.agent is AGENT}
    raised: list[Finding] = []
    for result in results:
        rule = rules[result.rule_id]
        finding = _policy_finding(result, rule, inp.case_id, inp.run_no)
        if finding is not None:
            ctx.out.write_finding(finding)
            raised.append(finding)
            continue
        old = existing.get(_finding_id(inp.case_id, inp.run_no, f"RULE|{rule.rule_id}"))
        if old is not None and old.status is ObjectionStatus.OPEN:
            ctx.out.write_finding(_supersede(old))
    none_feasible_id = _finding_id(inp.case_id, inp.run_no, "NO_FEASIBLE_STRUCTURE")
    infeasible = len(proposals) == 1 and proposals[0].binding_constraint == "NONE_FEASIBLE"
    if infeasible:
        finding = Finding(
            finding_id=none_feasible_id,
            code="NO_FEASIBLE_STRUCTURE",
            severity=Severity.HIGH,
            basis=FactBasis.MISSING,
            agent=AGENT,
            run_no=inp.run_no,
            summary="Structuring found no feasible loan structure.",
            params={"no_txn_reason": NO_REASON_NONE_FEASIBLE},
        )
        ctx.out.write_finding(finding)
        raised.append(finding)
    else:
        old = existing.get(none_feasible_id)
        if old is not None and old.status is ObjectionStatus.OPEN:
            ctx.out.write_finding(_supersede(old))
    return tuple(raised)
