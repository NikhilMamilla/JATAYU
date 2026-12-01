"""AuditEvent: one append-only, hash-chained audit record. master.md 7.2 #17.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

`compute_audit_hash`'s exact serialisation (required to be documented and frozen with a golden
test, per the master): `hash = sha256(utf8((prev_hash or "") + canonical_json(event_fields)))`,
where `canonical_json` is `json.dumps(event_fields, sort_keys=True, separators=(",", ":"),
ensure_ascii=True)`. `event_fields` must already be JSON-primitive (`str | int | bool | None`) —
this function does not serialise a `datetime` itself; callers pass `at` as an ISO-8601 string.
This exact scheme is frozen by `tests/contracts/test_audit.py::test_compute_audit_hash_golden`.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from saakshya.contracts.ids import CaseId

AuditFieldValue = str | int | bool | None


class AuditEvent(BaseModel):
    """One entry in the append-only, hash-chained audit log. Producer: the store, in the same
    transaction as the state change it records. Consumer: audit routers, replay/debug."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    seq: int = Field(ge=0)
    case_id: CaseId | None = None
    actor: str = Field(min_length=1)
    action: str = Field(min_length=1)
    payload_json: str
    prev_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    at: datetime


def compute_audit_hash(prev_hash: str | None, event_fields: Mapping[str, AuditFieldValue]) -> str:
    """Compute one audit event's hash. See module docstring for the exact, frozen algorithm."""

    canonical = json.dumps(event_fields, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    material = (prev_hash or "") + canonical
    return hashlib.sha256(material.encode("utf-8")).hexdigest()
