"""`StoreAgentWriter`: the store's implementation of `contracts.ports.AgentWriter`.

Owner: Nikhil. Allowed imports: contracts, stdlib only.

One instance is bound to exactly one `(case_id, run_no, agent)` — the context of a single
agent's call, created by whatever constructs `AgentContext` (the orchestrator, W1-09; a test, in
the meantime). It stamps that `case_id`/`run_no` onto every record that does not already carry
both itself, and rejects a record whose own producer disagrees with the writer's bound `agent`:

- `Finding.agent`, `Metric.agent` — checked directly.
- `AgentMessage.frm` — the sending agent is this writer's natural "producer" field.
- `Objection.raised_by` (v0.2.1) — checked directly, same as `Finding`/`Metric`; distinct from
  `owner_agent`, who must act on it.
- `RiskAssessment.agent` — already pinned to `CREDIT_RISK` by the contract's own validator
  (automatic); this writer additionally requires the bound agent to be `CREDIT_RISK`.
- `write_policy_results`/`write_proposal`/`write_cam_version` (v0.2.1) — `PolicyResult`,
  `LoanProposal`, `CamVersion` carry no producer-agent field of their own, so the binding rule
  is enforced here instead: `write_policy_results` only from a writer bound to `POLICY`,
  `write_proposal` only from `STRUCTURING`, `write_cam_version` only from `CAM_WRITER`.

Every `ev_id` a record cites is checked against the bound `EvidenceResolver` before the write
(EV-3, architecture.md 5.5): an unknown or cross-case id is rejected, never silently dropped.
`code`/`params` validity is already enforced by the contract models themselves at construction
time (e.g. `Finding._code_is_registered`); this writer does not re-check it.

Each `write_*` call is its own transaction and is idempotent: writing the same record twice
(same deterministic id) is a no-op the second time, never a duplicate or an error. The one
exception is `write_policy_results` (item 13, 3 Dec 2026 session): a second write for a
`rule_id` already present in `(case_id, run_no)` *replaces* that row rather than being ignored
(a Challenger loop-back re-running Structuring legitimately rewrites PROPOSAL-stage rules in
the same run), and appends one `AuditAction.POLICY_RESULTS_REPLACED` event per replaced rule.
`write_policy_results` writes every result in its tuple inside one transaction (one evaluation,
written together) — `PolicyResult` carries no `case_id`/`run_no` of its own, unlike
`LoanProposal`/`CamVersion`, which do and are checked against the writer's bound values.
"""

from __future__ import annotations

import sqlite3

from saakshya.contracts.audit import ActorKind, AuditAction
from saakshya.contracts.cam import CamVersion
from saakshya.contracts.enums import AgentName
from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import CaseId, EvidenceId
from saakshya.contracts.messages import AgentMessage
from saakshya.contracts.metrics import Metric
from saakshya.contracts.objections import Objection
from saakshya.contracts.policy import PolicyResult
from saakshya.contracts.ports import Clock, EvidenceResolver
from saakshya.contracts.proposal import LoanProposal
from saakshya.contracts.risk import RiskAssessment
from saakshya.store import audit_chain, db
from saakshya.store.repos import (
    cam_versions,
    findings,
    messages,
    metrics,
    objections,
    policy_results,
    proposals,
    risk_assessments,
)


class ForeignAgentError(ValueError):
    """Raised when a record's producer field does not match the writer's bound agent."""


class UnknownEvidenceError(ValueError):
    """Raised when a record cites an `ev_id` the `EvidenceResolver` cannot find for this case."""


class WrongRunError(ValueError):
    """Raised when a record's own `run_no` disagrees with the writer's bound run."""


class StoreAgentWriter:
    """Bound to one `(case_id, run_no, agent)`. See module docstring."""

    def __init__(
        self,
        conn: sqlite3.Connection,
        clock: Clock,
        resolver: EvidenceResolver,
        *,
        case_id: CaseId,
        run_no: int,
        agent: AgentName,
    ) -> None:
        self._conn = conn
        self._clock = clock
        self._resolver = resolver
        self._case_id = case_id
        self._run_no = run_no
        self._agent = agent

    def _check_ev_ids(self, ev_ids: tuple[EvidenceId, ...]) -> None:
        for ev_id in ev_ids:
            if not self._resolver.exists(ev_id, self._case_id):
                raise UnknownEvidenceError(
                    f"ev_id {ev_id!r} does not exist in case {self._case_id!r}"
                )

    def write_finding(self, finding: Finding) -> None:
        if finding.agent != self._agent:
            raise ForeignAgentError(
                f"finding.agent={finding.agent!r} does not match writer's agent {self._agent!r}"
            )
        if finding.run_no != self._run_no:
            raise WrongRunError(
                f"finding.run_no={finding.run_no} does not match writer's run_no {self._run_no}"
            )
        self._check_ev_ids(finding.ev_ids)
        with db.transaction(self._conn):
            findings.insert_finding(self._conn, self._case_id, finding, at=self._clock.now())

    def write_metric(self, metric: Metric) -> None:
        if metric.agent != self._agent:
            raise ForeignAgentError(
                f"metric.agent={metric.agent!r} does not match writer's agent {self._agent!r}"
            )
        if metric.run_no != self._run_no:
            raise WrongRunError(
                f"metric.run_no={metric.run_no} does not match writer's run_no {self._run_no}"
            )
        self._check_ev_ids(metric.input_ev_ids)
        with db.transaction(self._conn):
            metrics.insert_metric(self._conn, self._case_id, metric, at=self._clock.now())

    def write_objection(self, objection: Objection) -> None:
        if objection.raised_by != self._agent:
            raise ForeignAgentError(
                f"objection.raised_by={objection.raised_by!r} does not match writer's agent {self._agent!r}"
            )
        self._check_ev_ids(objection.ev_ids)
        with db.transaction(self._conn):
            objections.insert_objection(
                self._conn, self._case_id, self._run_no, objection, at=self._clock.now()
            )

    def write_message(self, message: AgentMessage) -> None:
        if message.frm != self._agent:
            raise ForeignAgentError(
                f"message.frm={message.frm!r} does not match writer's agent {self._agent!r}"
            )
        self._check_ev_ids(message.ev_ids)
        with db.transaction(self._conn):
            messages.insert_message(
                self._conn, self._case_id, self._run_no, message, at=self._clock.now()
            )

    def write_risk_assessment(self, risk_assessment: RiskAssessment) -> None:
        if self._agent != AgentName.CREDIT_RISK:
            raise ForeignAgentError(
                f"write_risk_assessment called on a writer bound to {self._agent!r}, not CREDIT_RISK"
            )
        if risk_assessment.case_id != self._case_id or risk_assessment.run_no != self._run_no:
            raise WrongRunError(
                "risk_assessment.case_id/run_no does not match the writer's bound run"
            )
        all_ev_ids = tuple(ev for factor in risk_assessment.factors for ev in factor.ev_ids)
        self._check_ev_ids(all_ev_ids)
        with db.transaction(self._conn):
            risk_assessments.insert_risk_assessment(
                self._conn, risk_assessment, at=self._clock.now()
            )

    def write_policy_results(self, results: tuple[PolicyResult, ...]) -> None:
        if self._agent != AgentName.POLICY:
            raise ForeignAgentError(
                f"write_policy_results called on a writer bound to {self._agent!r}, not POLICY"
            )
        for result in results:
            self._check_ev_ids(result.input_ev_ids)
        with db.transaction(self._conn):
            now = self._clock.now()
            replaced = policy_results.replace_policy_results(
                self._conn, self._case_id, self._run_no, results, at=now
            )
            for rule_id, old_outcome in replaced:
                audit_chain.append_event(
                    self._conn,
                    action=AuditAction.POLICY_RESULTS_REPLACED,
                    actor_kind=ActorKind.SYSTEM,
                    case_id=self._case_id,
                    run_no=self._run_no,
                    subject_ref=rule_id,
                    error_code=old_outcome,
                    request_id=f"policy-rewrite-{self._case_id}-{self._run_no}",
                    at=now,
                )

    def write_proposal(self, proposal: LoanProposal) -> None:
        if self._agent != AgentName.STRUCTURING:
            raise ForeignAgentError(
                f"write_proposal called on a writer bound to {self._agent!r}, not STRUCTURING"
            )
        if proposal.case_id != self._case_id or proposal.run_no != self._run_no:
            raise WrongRunError("proposal.case_id/run_no does not match the writer's bound run")
        with db.transaction(self._conn):
            proposals.insert_proposal(self._conn, proposal, at=self._clock.now())

    def write_cam_version(self, cam_version: CamVersion) -> None:
        if self._agent != AgentName.CAM_WRITER:
            raise ForeignAgentError(
                f"write_cam_version called on a writer bound to {self._agent!r}, not CAM_WRITER"
            )
        if cam_version.case_id != self._case_id or cam_version.run_no != self._run_no:
            raise WrongRunError("cam_version.case_id/run_no does not match the writer's bound run")
        all_ev_ids = tuple(ev for sentence in cam_version.sentences for ev in sentence.ev_ids)
        self._check_ev_ids(all_ev_ids)
        with db.transaction(self._conn):
            cam_versions.insert_cam_version(self._conn, cam_version, at=self._clock.now())
