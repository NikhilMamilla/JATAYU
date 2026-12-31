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

Each `write_*` call is its own transaction. A first write for a key inserts, but only while the
run is `RUNNING`: a late worker of a finished or superseded run gets `StaleRunError` and nothing is
stored. A second write for the same key depends on the table (4 Dec 2026 decisions; full table in
`docs/architecture/store.md`):

- identical content: always a no-op, never an error.
- `metrics`, `risk_assessments`, `proposals`, `findings`, `policy_results`: different content
  REPLACES the
  row, but only while the run is `RUNNING` (`lifecycle.require_running_run`, else
  `StaleRunError` and nothing is replaced), in one transaction with one audit event per
  replaced row (`RECORD_REPLACED`; `POLICY_RESULTS_REPLACED` for policy results).
- `cam_versions`, `objections` (material fields): different content raises
  `ConflictingWriteError`, never overwrites. Nothing is written. The one exception: an `OPEN`
  objection re-written as `SUPERSEDED` (a later round no longer raises it) with nothing else
  changed is replaced, only while the run is `RUNNING`, with one `RECORD_REPLACED` event.

`write_policy_results` writes every result in its tuple inside one transaction (one evaluation,
written together) — `PolicyResult` carries no `case_id`/`run_no` of its own, unlike
`LoanProposal`/`CamVersion`, which do and are checked against the writer's bound values.
"""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime

from saakshya.contracts.audit import ActorKind, AuditAction
from saakshya.contracts.cam import CamVersion
from saakshya.contracts.enums import AgentName, ObjectionStatus
from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import CaseId, EvidenceId
from saakshya.contracts.messages import AgentMessage
from saakshya.contracts.metrics import Metric
from saakshya.contracts.objections import Objection
from saakshya.contracts.policy import PolicyResult
from saakshya.contracts.ports import Clock, EvidenceResolver
from saakshya.contracts.proposal import LoanProposal
from saakshya.contracts.risk import RiskAssessment
from saakshya.store import audit_chain, db, lifecycle
from saakshya.store.repos import (
    cam_versions,
    cases,
    findings,
    messages,
    metrics,
    objections,
    policy_results,
    proposals,
    risk_assessments,
)
from saakshya.store.write_errors import ConflictingWriteError


def _material(o: Objection) -> tuple[object, ...]:
    """The fields whose change makes a re-raised objection a different objection for the
    approval gate. Free text (`summary`, `basis`, `ev_ids`, ...) is deliberately not here:
    keep the first."""
    return (o.severity, o.blocker_class, o.origin, o.status, o.phase)


def _is_supersede(stored: Objection, new: Objection) -> bool:
    """OPEN -> SUPERSEDED with every other material field unchanged."""
    return (
        stored.status == ObjectionStatus.OPEN
        and new.status == ObjectionStatus.SUPERSEDED
        and _material(stored.model_copy(update={"status": new.status})) == _material(new)
    )


class ForeignAgentError(ValueError):
    """Raised when a record's producer field does not match the writer's bound agent."""


class UnknownEvidenceError(ValueError):
    """Raised when a record cites an `ev_id` the `EvidenceResolver` cannot find for this case."""


class WrongRunError(ValueError):
    """Raised when a record's own `run_no` disagrees with the writer's bound run."""


_SUBJECT_REF_MAX = 64


def record_subject_ref(table: str, record_id: str | None = None) -> str:
    """`RECORD_REPLACED`'s `subject_ref`: `<table>:<id>`, or the bare table name when the table
    has no id of its own. When longer than the 64-character cap, the id is cut to its first
    `64 - len(table) - 1` characters (documented in the `AuditAction.RECORD_REPLACED`
    docstring); the table name is never cut."""
    if record_id is None:
        return table
    return f"{table}:{record_id}"[:_SUBJECT_REF_MAX]


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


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

    def _guard_replace(self, what: str) -> None:
        lifecycle.require_running_run(self._conn, self._case_id, self._run_no, what)

    def _guard_insert(self, what: str) -> None:
        """A new row is as visible to the officer as a changed one, so a late worker may not add one
        either. A case that never had a run has no late worker."""
        case = cases.get_case(self._conn, self._case_id)
        if case is None or case.current_run_no is not None:
            self._guard_replace(what)

    def _audit_replaced(self, subject_ref: str, old_hash: str, now: datetime) -> None:
        audit_chain.append_event(
            self._conn,
            action=AuditAction.RECORD_REPLACED,
            actor_kind=ActorKind.SYSTEM,
            case_id=self._case_id,
            run_no=self._run_no,
            subject_ref=subject_ref,
            error_code=old_hash,
            request_id=f"record-replace-{self._case_id}-{self._run_no}",
            at=now,
        )

    def _conflict(self, table: str, key: str) -> ConflictingWriteError:
        return ConflictingWriteError(
            f"{table} {key!r} already exists in case {self._case_id!r} run {self._run_no} "
            "with different content; this table is never overwritten",
            case_id=self._case_id,
            run_no=self._run_no,
            table=table,
            key=key,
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
            old = findings.get_finding_payload(self._conn, finding.finding_id)
            if old is None:
                self._guard_insert("finding")
                findings.insert_finding(self._conn, self._case_id, finding, at=self._clock.now())
            elif old != finding.model_dump_json():
                now = self._clock.now()
                self._guard_replace("finding replace")
                findings.replace_finding(self._conn, finding, at=now)
                self._audit_replaced(
                    record_subject_ref("findings", finding.finding_id), _sha256(old), now
                )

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
            now = self._clock.now()
            old = metrics.get_metric_payload(self._conn, metric.metric_id)
            if old is None:
                self._guard_insert("metric")
                metrics.insert_metric(self._conn, self._case_id, metric, at=now)
            elif old != metric.model_dump_json():
                self._guard_replace("metric replace")
                metrics.replace_metric(self._conn, metric, at=now)
                self._audit_replaced(
                    record_subject_ref("metrics", metric.metric_id), _sha256(old), now
                )

    def write_objection(self, objection: Objection) -> None:
        if objection.raised_by != self._agent:
            raise ForeignAgentError(
                f"objection.raised_by={objection.raised_by!r} does not match writer's agent {self._agent!r}"
            )
        self._check_ev_ids(objection.ev_ids)
        with db.transaction(self._conn):
            stored = objections.get_objection(self._conn, objection.objection_id)
            if stored is None:
                self._guard_insert("objection")
                objections.insert_objection(
                    self._conn, self._case_id, self._run_no, objection, at=self._clock.now()
                )
            elif _material(stored) != _material(objection):
                if not _is_supersede(stored, objection):
                    raise self._conflict("objections", objection.objection_id)
                # A later round no longer raises it: the one allowed change of a stored
                # objection. CLEARED is never overwritten (it is not OPEN, so it raises above).
                now = self._clock.now()
                self._guard_replace("objection supersede")
                objections.replace_objection(self._conn, objection, at=now)
                self._audit_replaced(
                    record_subject_ref("objections", objection.objection_id),
                    _sha256(stored.model_dump_json()),
                    now,
                )

    def write_message(self, message: AgentMessage) -> None:
        if message.frm != self._agent:
            raise ForeignAgentError(
                f"message.frm={message.frm!r} does not match writer's agent {self._agent!r}"
            )
        self._check_ev_ids(message.ev_ids)
        with db.transaction(self._conn):
            self._guard_insert("message")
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
            now = self._clock.now()
            old = risk_assessments.get_risk_assessment_payload(
                self._conn, self._case_id, self._run_no
            )
            if old is None:
                self._guard_insert("risk assessment")
                risk_assessments.insert_risk_assessment(self._conn, risk_assessment, at=now)
            elif old != risk_assessment.model_dump_json():
                self._guard_replace("risk assessment replace")
                risk_assessments.replace_risk_assessment(self._conn, risk_assessment, at=now)
                self._audit_replaced(record_subject_ref("risk_assessments"), _sha256(old), now)

    def write_policy_results(self, results: tuple[PolicyResult, ...]) -> None:
        if self._agent != AgentName.POLICY:
            raise ForeignAgentError(
                f"write_policy_results called on a writer bound to {self._agent!r}, not POLICY"
            )
        for result in results:
            self._check_ev_ids(result.input_ev_ids)
        if not results:
            return
        with db.transaction(self._conn):
            now = self._clock.now()
            # Hardening 43: a row equal to the stored one is a replay; write and log only the rest.
            stored = {
                existing.rule_id: existing.model_dump_json()
                for existing in policy_results.list_policy_results(
                    self._conn, self._case_id, self._run_no
                )
            }
            changed = tuple(r for r in results if stored.get(r.rule_id) != r.model_dump_json())
            if not changed:
                return
            if any(r.rule_id in stored for r in changed):
                self._guard_replace("policy result replace")
            else:
                self._guard_insert("policy result")
            replaced = policy_results.replace_policy_results(
                self._conn, self._case_id, self._run_no, changed, at=now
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
            now = self._clock.now()
            old_hash = proposals.get_proposal_hash(self._conn, proposal.proposal_id)
            if old_hash is None:
                self._guard_insert("proposal")
                proposals.insert_proposal(self._conn, proposal, at=now)
            elif old_hash != proposal.proposal_hash:
                self._guard_replace("proposal replace")
                proposals.replace_proposal(self._conn, proposal, at=now)
                self._audit_replaced(
                    record_subject_ref("proposals", proposal.proposal_id), old_hash, now
                )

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
            old_hash = cam_versions.get_cam_hash(
                self._conn, self._case_id, self._run_no, cam_version.version_no
            )
            if old_hash is None:
                self._guard_insert("cam version")
                cam_versions.insert_cam_version(self._conn, cam_version, at=self._clock.now())
            elif old_hash != cam_version.cam_hash:
                raise self._conflict("cam_versions", cam_version.cam_id)
