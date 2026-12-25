"""AuditEvent: one append-only, hash-chained audit record. master.md 7.2 #17.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

Supersedes the master-prompt-verbatim v0.1 shape per CCR-004 item 6 (decisions B6, v0.2):
`action` is a closed `AuditAction` enum, not free text; `actor`/`payload_json` are replaced by
typed fields (`actor_kind`, `actor_user_id`, `case_id`, `run_no`, `subject_ref`, `error_code`,
`request_id`, `client_ip`) so the table cannot hold a free blob — no names, PAN, amounts or
document text belongs in any of these fields (S-5).

`compute_audit_hash`'s exact serialisation (required to be documented and frozen with a golden
test, per the master): `hash = sha256(utf8((prev_hash or "") + canonical_json(event_fields)))`,
where `canonical_json` is `json.dumps(event_fields, sort_keys=True, separators=(",", ":"),
ensure_ascii=True)`. `event_fields` must already be JSON-primitive (`str | int | bool | None`) —
this function does not serialise a `datetime` itself; callers pass `at` as an ISO-8601 string.
This exact scheme is re-frozen for the v0.2 field shape by
`tests/contracts/test_audit.py::test_compute_audit_hash_golden_no_prev`.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from saakshya.contracts.ids import CaseId

AuditFieldValue = str | int | bool | None


class ActorKind(StrEnum):
    """Who performed the audited action."""

    USER = "USER"
    SYSTEM = "SYSTEM"


class AuditAction(StrEnum):
    """Every action the audit log may record (CCR-004 item 6 table plus system actions)."""

    AUTH_LOGIN_SUCCEEDED = "AUTH_LOGIN_SUCCEEDED"
    AUTH_LOGIN_FAILED = "AUTH_LOGIN_FAILED"
    AUTH_LOCKED_OUT = "AUTH_LOCKED_OUT"
    AUTH_LOGOUT = "AUTH_LOGOUT"
    CASE_CREATED = "CASE_CREATED"
    RUN_STARTED = "RUN_STARTED"
    RUN_COMPLETED = "RUN_COMPLETED"
    RUN_FAILED = "RUN_FAILED"
    CASE_STATUS_CHANGED = "CASE_STATUS_CHANGED"
    DOCUMENT_REGISTERED = "DOCUMENT_REGISTERED"
    LEDGER_DRAFT_CREATED = "LEDGER_DRAFT_CREATED"
    OBJECTION_ANSWERED = "OBJECTION_ANSWERED"
    DECISION_ACCEPTED = "DECISION_ACCEPTED"
    DECISION_REFUSED = "DECISION_REFUSED"
    AUDIT_CHAIN_VERIFIED = "AUDIT_CHAIN_VERIFIED"
    JOB_REQUEUED = "JOB_REQUEUED"
    JOB_ABANDONED = "JOB_ABANDONED"
    DOCUMENT_REJECTED = "DOCUMENT_REJECTED"
    """CCR-001 item 14. Carries `error_code`."""
    DOCUMENT_UNLOCK_FAILED = "DOCUMENT_UNLOCK_FAILED"
    """CCR-001 item 14. One event per wrong password; the password itself is never recorded —
    `AuditEvent` has no field that could carry it."""
    DOCUMENT_INGESTED = "DOCUMENT_INGESTED"
    """CCR-001 item 14. `subject_ref` = `doc_id`, written with the checkpoint."""
    USER_CREATED = "USER_CREATED"
    """Request 5c (REQUESTS_TO_NIKHIL.md). The password/hash is never recorded — `AuditEvent`
    has no field that could carry it."""
    POLICY_RESULTS_REPLACED = "POLICY_RESULTS_REPLACED"
    """Item 13 (3 Dec 2026 session): a Policy re-evaluation (e.g. a Challenger loop-back
    re-running Structuring) replaced an existing rule's result for the same run. One event per
    replaced rule: `subject_ref` is the `rule_id`, `error_code` carries the old `outcome`
    (`PASS`/`FAIL`/`UNKNOWN` — not an `E-` code, same reuse of the field as
    `error_code="SUPERSEDED"` elsewhere)."""
    CUSTOMER_MESSAGE_SENT = "CUSTOMER_MESSAGE_SENT"
    """CCR-011. A mail server took a message to the customer. `subject_ref` is the message id. The event holds
    no text and no address: `AuditEvent` has no field that could carry them."""
    RECORD_REPLACED = "RECORD_REPLACED"
    """Contracts 0.2.6 (4 Dec 2026): a store writer replaced an existing row of `metrics`,
    `risk_assessments`, `proposals` or `findings` for the same run (one generic action, not one
    per table).
    One event per replaced row. `case_id`/`run_no` are on the event itself. `subject_ref` is
    `<table>:<id>` (`metrics:<metric_id>`, `proposals:<proposal_id>`,
    `findings:<finding_id>`); `risk_assessments` has no
    id of its own (its key is `case_id`+`run_no`), so its `subject_ref` is the bare table name.
    `subject_ref` is capped at 64 characters: when `<table>:<id>` is longer, the id is cut to its
    first `64 - len(table) - 1` characters — a fixed-length id prefix, never anything else
    (current real ids are 20-30 characters and never hit the cap). `error_code` carries the OLD
    row's content hash (sha256 of its stored payload; the old `proposal_hash` for proposals) —
    detail, not an `E-` code, same reuse of the field as `POLICY_RESULTS_REPLACED` and
    `error_code="SUPERSEDED"`."""


class AuditEvent(BaseModel):
    """One entry in the append-only, hash-chained audit log. Producer: the store, in the same
    transaction as the state change it records. Consumer: audit routers, replay/debug."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    seq: int = Field(ge=0)
    action: AuditAction
    actor_kind: ActorKind
    actor_user_id: str | None = None
    case_id: CaseId | None = None
    run_no: int | None = Field(default=None, ge=1)
    subject_ref: str | None = Field(default=None, max_length=64)
    error_code: str | None = None
    request_id: str = Field(min_length=1)
    client_ip: str | None = None
    prev_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    at: datetime


def compute_audit_hash(prev_hash: str | None, event_fields: Mapping[str, AuditFieldValue]) -> str:
    """Compute one audit event's hash. See module docstring for the exact, frozen algorithm."""

    canonical = json.dumps(event_fields, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    material = (prev_hash or "") + canonical
    return hashlib.sha256(material.encode("utf-8")).hexdigest()
