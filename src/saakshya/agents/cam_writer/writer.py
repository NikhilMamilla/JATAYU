"""CAM assembly: claims to one `CamVersion`. Pure code, no model, no I/O.

Owner: Saket. Allowed imports: standard library, contracts, this package. Status: IMPLEMENTED
(W2-SK-05 part 3).

- `version_no` is the highest existing one plus one (decided by Nikhil, 4 Dec 2026); when the facts
  are unchanged the latest version is rebuilt at its own number, found identical, and nothing new
  is written (replay writes nothing).
- `deleted_count` and `total_candidate_sentences` are stored; when `deleted * 100 > total *
  max_deleted_ratio_pct` (integer arithmetic) the memo gets one extra sentence saying it is
  incomplete and `insufficient_evidence` is set. The Challenger's `CHK_CAM_INSUFFICIENT_EVIDENCE`
  objection is raised by the Challenger, not here.
- Same inputs give a byte-identical memo (and the same `cam_hash`): fixed order, deterministic
  ids, no clock, no randomness.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from saakshya.agents.cam_writer.claims import ClaimInputs, build_claims, missing_claim
from saakshya.agents.cam_writer.contract_adapter import build_cam_version
from saakshya.agents.cam_writer.planner import (
    BLOCKED_BY_OBJECTION,
    BLOCKED_PROPOSAL,
    TEMPLATES,
    plan_sentences,
)
from saakshya.contracts.cam import CamVersion
from saakshya.contracts.enums import BlockerClass, ObjectionStatus

DEFAULT_MAX_DELETED_RATIO_PCT: Final = 20
"""`config/app.yaml` `cam.max_deleted_ratio_pct` (provisional, CCR-002 item 11)."""

LIMITATIONS: Final = (
    "All figures come from synthetic data and a synthetic policy.",
    "This memo supports a human decision; it does not make one.",
    "Sector screening uses the registered activity code, which cannot identify a crypto business.",
)
INFLOW_METRIC_CODE: Final = "INFLOW_CONCENTRATION"
INFLOW_RULE_ID: Final = "POL-CON-001"
INFLOW_LIMITATION: Final = (
    "The share of the largest payer can be too low when one payer appears under several names. "
    "An uploaded statement gives no payer names yet, so there this share stays unknown."
)
"""Added after `LIMITATIONS` only when the case has the metric or the rule result (it would be
noise on a case the check never touched). Display only: no figure and no evidence id."""
INCOMPLETE_WHAT: Final = "a complete verified memo"


def limitations_for(inp: ClaimInputs) -> tuple[str, ...]:
    """The base limitations, plus the inflow concentration line when this case has an
    `INFLOW_CONCENTRATION` metric or a `POL-CON-001` result."""
    touched = any(m.code == INFLOW_METRIC_CODE for m in inp.metrics) or any(
        r.rule_id == INFLOW_RULE_ID for r in inp.policy_results
    )
    return (*LIMITATIONS, INFLOW_LIMITATION) if touched else LIMITATIONS


@dataclass(frozen=True)
class CamResult:
    version: CamVersion
    write: bool
    """False when the latest stored version is identical, so nothing new should be written."""


def build_cam(
    inp: ClaimInputs,
    existing: Sequence[CamVersion],
    *,
    max_deleted_ratio_pct: int = DEFAULT_MAX_DELETED_RATIO_PCT,
    templates: Mapping[str, str] = TEMPLATES,
) -> CamResult:
    claims = list(build_claims(inp))
    hard = {
        o.code
        for o in inp.objections
        if o.blocker_class == BlockerClass.HARD and o.status == ObjectionStatus.OPEN
    }
    planned = plan_sentences(
        case_id=inp.case_id,
        run_no=inp.run_no,
        claims=claims,
        resolves=inp.resolves,
        templates=templates,
        blocked=None
        if not hard
        else BLOCKED_PROPOSAL
        if "CHK_POLICY_HARD" in hard
        else BLOCKED_BY_OBJECTION,
    )
    sentences = list(planned.sentences)
    total = planned.total_candidates
    deleted = planned.deleted_count
    insufficient = total > 0 and deleted * 100 > total * max_deleted_ratio_pct
    if insufficient:
        extra = plan_sentences(
            case_id=inp.case_id,
            run_no=inp.run_no,
            claims=[missing_claim(inp, INCOMPLETE_WHAT)],
            resolves=inp.resolves,
            templates=templates,
        )
        sentences += list(extra.sentences)
        total += extra.total_candidates
        deleted += extra.deleted_count

    limitations = limitations_for(inp)
    latest = max(existing, key=lambda v: v.version_no, default=None)

    def make(version_no: int) -> CamVersion:
        return build_cam_version(
            case_id=inp.case_id,
            run_no=inp.run_no,
            version_no=version_no,
            sentences=sentences,
            deleted_count=deleted,
            total_candidate_sentences=total,
            fallback_used=False,
            insufficient_evidence=insufficient,
            limitations=limitations,
        )

    if latest is not None:
        same = make(latest.version_no)
        if same.cam_hash == latest.cam_hash:
            return CamResult(version=latest, write=False)
        return CamResult(version=make(latest.version_no + 1), write=True)
    return CamResult(version=make(1), write=True)
