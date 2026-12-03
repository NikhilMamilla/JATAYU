"""Claim, CamSentence, CamVersion, and the CAM's canonical hash. master.md 7.2 #15.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

`Claim.confidence` reuses the 0..100 integer-percent convention `Evidence.confidence_pct`
already established, since the master gives no type for it (DECISIONS_LOG 2026-12-01).
`claim_code` is NOT validated against `codes.CLAIM_CODES`: that registry is empty (open for
Saket's CCR), same reasoning as `Objection.code`/`PolicyRule.rule_id` (DECISIONS_LOG entry 12).

`CamSentence.section` and `CamVersion.limitations` complete CCR-004 item 4 (decisions B4,
amended E6): no value list for `section` is given anywhere, so it is a plain non-empty `str`,
same reasoning as `claim_code` above. `CamSentence.status` is NOT added (amendment E6):
`CamVersion.deleted_count` already carries that count. Both new fields are included in
`compute_cam_hash`'s golden test."""

from __future__ import annotations

import hashlib
import json

from pydantic import BaseModel, ConfigDict, Field

from saakshya.contracts.enums import FactBasis
from saakshya.contracts.findings import FindingParamValue
from saakshya.contracts.ids import CamId, CaseId, ClaimId, EvidenceId, SentenceId


class Claim(BaseModel):
    """One evidence-grounded fact the CAM may state. Producer: the claim builder (code, not
    LLM). Consumer: CAM Writer (rewords only, never adds facts)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    claim_id: ClaimId
    claim_code: str = Field(min_length=1)
    params: dict[str, FindingParamValue] = Field(default_factory=dict)
    ev_ids: tuple[EvidenceId, ...] = ()
    basis: FactBasis
    confidence: int = Field(ge=0, le=100)


class CamSentence(BaseModel):
    """One rendered CAM sentence, grounded in one or more claims. Producer: CAM Writer.
    Consumer: the CAM verifier, human review."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    sentence_id: SentenceId
    section: str = Field(min_length=1)
    claim_ids: tuple[ClaimId, ...] = Field(min_length=1)
    template: str
    rendered_text: str
    ev_ids: tuple[EvidenceId, ...] = ()


class CamVersion(BaseModel):
    """One versioned Credit Appraisal Memo. Producer: CAM Writer + verifier. Consumer: human
    review, `Decision.cam_hash`. `cam_hash` is computed by `compute_cam_hash`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    cam_id: CamId
    case_id: CaseId
    run_no: int = Field(ge=1)
    version_no: int = Field(ge=1)
    sentences: tuple[CamSentence, ...] = ()
    deleted_count: int = Field(ge=0, strict=True)
    limitations: tuple[str, ...] = ()
    cam_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


def compute_cam_hash(cam_version: CamVersion) -> str:
    """Canonical sha256 of `cam_version`'s fields, excluding `cam_hash` itself — same
    sorted-key-JSON scheme as `compute_proposal_hash`. Deterministic and order-independent."""

    data = cam_version.model_dump(mode="json", exclude={"cam_hash"})
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
