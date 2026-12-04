"""Case/document/run/job identifiers and the deterministic evidence-ID builder.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

`CaseId`/`DocId`/`RunId`/`JobId` and the other v0.1 entity ids below use a shared readable,
path-safe string id; demo cases look like CASE-A001. `EvidenceId` is architecture-mandated and
exact (architecture.md 5.5, master.md 7.2 #1) and is unaffected by this choice.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Annotated, NamedTuple

from pydantic import StringConstraints

_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{2,63}$"

CaseId = Annotated[str, StringConstraints(pattern=_ID_PATTERN)]
"""Identifies one loan case. Producer: case-creation path (store). Consumer: everyone."""

DocId = Annotated[str, StringConstraints(pattern=_ID_PATTERN)]
"""Identifies one uploaded document. Producer: ingestion/upload. Consumer: evidence, parsed docs, agents."""

RunId = Annotated[str, StringConstraints(pattern=_ID_PATTERN)]
"""Identifies one orchestrator run (attempt) of a case. Producer: `store.lifecycle.start_run`
(corrected v0.2.1 — not the orchestrator itself, which does not yet exist when a run row is
created; the orchestrator only ever reads/advances a run id that the store already assigned).
Consumer: everyone."""

JobId = Annotated[str, StringConstraints(pattern=_ID_PATTERN)]
"""Identifies one row in the worker job queue. Producer: store/jobs. Consumer: worker, sweeper."""

MetricId = Annotated[str, StringConstraints(pattern=_ID_PATTERN)]
"""Identifies one `Metric`. Same v0.1 id treatment as the other ids (DECISIONS_LOG 2026-12-01)."""

FindingId = Annotated[str, StringConstraints(pattern=_ID_PATTERN)]
"""Identifies one `Finding`. Same v0.1 id treatment as the other ids."""

ObjectionId = Annotated[str, StringConstraints(pattern=_ID_PATTERN)]
"""Identifies one `Objection`. Same v0.1 id treatment as the other ids."""

MsgId = Annotated[str, StringConstraints(pattern=_ID_PATTERN)]
"""Identifies one `AgentMessage`. Same v0.1 id treatment as the other ids."""

ProposalId = Annotated[str, StringConstraints(pattern=_ID_PATTERN)]
"""Identifies one `LoanProposal`. Same v0.1 id treatment as the other ids."""

ClaimId = Annotated[str, StringConstraints(pattern=_ID_PATTERN)]
"""Identifies one `Claim`. Same v0.1 id treatment as the other ids."""

SentenceId = Annotated[str, StringConstraints(pattern=_ID_PATTERN)]
"""Identifies one `CamSentence`. Same v0.1 id treatment as the other ids."""

CamId = Annotated[str, StringConstraints(pattern=_ID_PATTERN)]
"""Identifies one `CamVersion`. Same v0.1 id treatment as the other ids."""

DecisionId = Annotated[str, StringConstraints(pattern=_ID_PATTERN)]
"""Identifies one `Decision`. Same v0.1 id treatment as the other ids."""

SessionId = Annotated[str, StringConstraints(pattern=_ID_PATTERN)]
"""Identifies one upload session (CCR-001 item 3). Same v0.1 id treatment as the other ids."""

_EV_KINDS = "TRFPS"
_EV_ID_RE = re.compile(
    r"^ev:(?P<doc_short>[0-9A-F]{6}):(?P<kind>[TRFPS]):p(?P<page>\d{3}):r(?P<row>\d{3})$"
)

EvidenceId = Annotated[str, StringConstraints(pattern=_EV_ID_RE.pattern)]
"""`ev:{doc_short}:{kind}:p{page:03d}:r{row:03d}`. Kinds: T transaction, R table row, F field,
P page, S scan signal. `doc_short` is the first 6 hex chars of the document SHA-256, uppercase.
Deterministic: identical inputs always produce the identical id. Architecture.md 5.5."""


class ParsedEvId(NamedTuple):
    """The decomposed parts of an `EvidenceId`, as returned by `parse_ev_id`."""

    doc_short: str
    kind: str
    page: int
    row: int


def make_ev_id(doc_sha256: str, kind: str, page: int, row: int) -> str:
    """Build a deterministic `EvidenceId`. Raises `ValueError` on any invalid input.

    `doc_sha256` must be the full 64-hex-character SHA-256 of the document (case-insensitive on
    input; only its first 6 characters are used, uppercased). `kind` must be one of T/R/F/P/S.
    `page`/`row` must be in 0..999. Page 0 is reserved for whole-document evidence (metadata,
    revisions, an embedded file); every other page is 1-based. Row numbering (CCR-001 item 12a,
    decided): kind T rows are 1-based (the transaction's 1-based position on its page); kind F
    and kind S rows are 1-based (the field's or signal's 1-based position on its page); kind P
    keeps `row=0` (a page has no row of its own). This function does not silently coerce a
    caller's chosen row — it only validates the 0..999 range.
    """
    if len(doc_sha256) != 64 or not re.fullmatch(r"[0-9a-fA-F]{64}", doc_sha256):
        raise ValueError(f"doc_sha256 must be a 64-character hex SHA-256, got {doc_sha256!r}")
    if kind not in _EV_KINDS:
        raise ValueError(f"kind must be one of {_EV_KINDS!r}, got {kind!r}")
    if not (0 <= page <= 999):
        raise ValueError(f"page must be in 0..999, got {page}")
    if not (0 <= row <= 999):
        raise ValueError(f"row must be in 0..999, got {row}")
    ev_id = f"ev:{doc_sha256[:6].upper()}:{kind}:p{page:03d}:r{row:03d}"
    if not _EV_ID_RE.fullmatch(ev_id):  # defensive: must always hold given the checks above
        raise ValueError(f"built an invalid EvidenceId: {ev_id!r}")
    return ev_id


def parse_ev_id(s: str) -> ParsedEvId:
    """Decompose an `EvidenceId`. Raises `ValueError` if `s` does not match the exact format
    (including a lowercase `doc_short`, an unknown kind, or an out-of-range page/row)."""
    m = _EV_ID_RE.fullmatch(s)
    if m is None:
        raise ValueError(f"not a valid EvidenceId: {s!r}")
    return ParsedEvId(
        doc_short=m.group("doc_short"),
        kind=m.group("kind"),
        page=int(m.group("page")),
        row=int(m.group("row")),
    )


def make_claim_id(
    case_id: str,
    run_no: int,
    claim_code: str,
    params: dict[str, str | int | bool],
    ev_ids: tuple[str, ...],
) -> str:
    """Build a deterministic `ClaimId` (CCR-002 item 7): sha256 of the canonical JSON of
    `(case_id, run_no, claim_code, params sorted by key, ev_ids sorted)`, shortened to the same
    `_ID_PATTERN` style as the other id builders. Same inputs always give the same id;
    reordering `params`/`ev_ids` never changes it (both are sorted before hashing); changing
    any input does."""
    canonical = json.dumps(
        {
            "case_id": case_id,
            "run_no": run_no,
            "claim_code": claim_code,
            "params": dict(sorted(params.items())),
            "ev_ids": sorted(ev_ids),
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return f"CLAIM-{digest[:16]}"
