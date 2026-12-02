"""`StoreAgentWriter`: the store's implementation of `contracts.ports.AgentWriter`.

Owner: Nikhil. Allowed imports: contracts, stdlib only.

One instance is bound to exactly one `(case_id, run_no, agent)` — the context of a single
agent's call, created by whatever constructs `AgentContext` (the orchestrator, W1-09; a test, in
the meantime). It stamps that `case_id`/`run_no` onto every record (`Finding`/`Metric`/
`Objection`/`AgentMessage` do not carry `case_id`, and `Finding`/`Metric`/`Objection` do not carry
`run_no` either — see each repo module's docstring) and rejects a record whose own producer
field disagrees with the writer's bound `agent`:

- `Finding.agent`, `Metric.agent` — checked directly.
- `AgentMessage.frm` — the sending agent is this writer's natural "producer" field.
- `RiskAssessment.agent` — already pinned to `CREDIT_RISK` by the contract's own validator
  (automatic); this writer additionally requires the bound agent to be `CREDIT_RISK`.
- `Objection` carries no producer-agent field at all (only `owner_agent`, who must act on it,
  which is not necessarily who raised it) — flagged here, not invented: this writer does not
  reject an objection on agent grounds, only on evidence and run_no.

Every `ev_id` a record cites is checked against the bound `EvidenceResolver` before the write
(EV-3, architecture.md 5.5): an unknown or cross-case id is rejected, never silently dropped.
`code`/`params` validity is already enforced by the contract models themselves at construction
time (e.g. `Finding._code_is_registered`); this writer does not re-check it.

Each `write_*` call is its own transaction and is idempotent: writing the same record twice
(same deterministic id) is a no-op the second time, never a duplicate or an error.
"""

from __future__ import annotations

import sqlite3

from saakshya.contracts.enums import AgentName
from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import CaseId, EvidenceId
from saakshya.contracts.messages import AgentMessage
from saakshya.contracts.metrics import Metric
from saakshya.contracts.objections import Objection
from saakshya.contracts.ports import Clock, EvidenceResolver
from saakshya.contracts.risk import RiskAssessment
from saakshya.store import db
from saakshya.store.repos import findings, messages, metrics, objections, risk_assessments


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
