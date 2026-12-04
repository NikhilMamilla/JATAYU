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
`compute_cam_hash`'s golden test.

CCR-002 item 7 (contracts 0.2.4): `Claim` gains `section`, `placeholders`; `CamSentence` gains
`origin`; `CamVersion` gains `total_candidate_sentences`, `fallback_used`,
`insufficient_evidence`. `Claim.claim_code` is now validated against `codes.CLAIM_CODES`
(item 8) — the registry has a starter list, unlike `PolicyRule.rule_id`/`Objection.code`, whose
registries stay open."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from saakshya.contracts.codes import validate_code
from saakshya.contracts.enums import FactBasis
from saakshya.contracts.findings import FindingParamValue
from saakshya.contracts.ids import CamId, CaseId, ClaimId, EvidenceId, SentenceId

PlaceholderKind = Literal["PAISE", "RATIO", "COUNT", "PERCENT_BP", "DATE", "TEXT"]
CamSentenceOrigin = Literal["TEMPLATE", "LLM"]
_PLACEHOLDER_KEY_PATTERN = r"^[A-Z][A-Z0-9_]{0,39}$"


class PlaceholderSpec(BaseModel):
    """One declared placeholder a CAM sentence template fills in. CCR-002 item 7."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    kind: PlaceholderKind
    value_text: str


class Claim(BaseModel):
    """One evidence-grounded fact the CAM may state. Producer: the claim builder (code, not
    LLM). Consumer: CAM Writer (rewords only, never adds facts). `claim_code` is validated
    against `codes.CLAIM_CODES` (CCR-002 item 8)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    claim_id: ClaimId
    claim_code: str = Field(min_length=1)
    section: str = Field(min_length=1)
    placeholders: dict[str, PlaceholderSpec] = Field(default_factory=dict)
    params: dict[str, FindingParamValue] = Field(default_factory=dict)
    ev_ids: tuple[EvidenceId, ...] = ()
    basis: FactBasis
    confidence: int = Field(ge=0, le=100)

    @model_validator(mode="after")
    def _claim_code_is_registered(self) -> Self:
        if not validate_code("claim", self.claim_code):
            raise ValueError(f"unknown claim code: {self.claim_code!r}")
        return self

    @model_validator(mode="after")
    def _placeholder_keys_match_pattern(self) -> Self:
        for key in self.placeholders:
            if not re.fullmatch(_PLACEHOLDER_KEY_PATTERN, key):
                raise ValueError(
                    f"placeholders key {key!r} must match {_PLACEHOLDER_KEY_PATTERN!r}"
                )
        return self


class CamSentence(BaseModel):
    """One rendered CAM sentence, grounded in one or more claims. Producer: CAM Writer.
    Consumer: the CAM verifier, human review. `origin` added by CCR-002 item 7."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    sentence_id: SentenceId
    section: str = Field(min_length=1)
    claim_ids: tuple[ClaimId, ...] = Field(min_length=1)
    template: str
    rendered_text: str
    origin: CamSentenceOrigin = "TEMPLATE"
    ev_ids: tuple[EvidenceId, ...] = ()


class CamVersion(BaseModel):
    """One versioned Credit Appraisal Memo. Producer: CAM Writer + verifier. Consumer: human
    review, `Decision.cam_hash`. `cam_hash` is computed by `compute_cam_hash`.
    `total_candidate_sentences`/`fallback_used`/`insufficient_evidence` added by CCR-002
    item 7."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    cam_id: CamId
    case_id: CaseId
    run_no: int = Field(ge=1)
    version_no: int = Field(ge=1)
    sentences: tuple[CamSentence, ...] = ()
    deleted_count: int = Field(ge=0, strict=True)
    total_candidate_sentences: int = Field(default=0, ge=0, strict=True)
    """Defaults to 0 for backwards compatibility with callers built before this field existed
    (own judgement call, not specified by CCR-002 item 7); combined with `deleted_count`'s own
    default-free requirement, a caller that cares must still supply both to stay consistent."""
    fallback_used: bool = False
    insufficient_evidence: bool = False
    limitations: tuple[str, ...] = ()
    cam_hash: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _deleted_count_within_candidates(self) -> Self:
        if self.deleted_count > self.total_candidate_sentences:
            raise ValueError("deleted_count must not exceed total_candidate_sentences")
        return self


def compute_cam_hash(cam_version: CamVersion) -> str:
    """Canonical sha256 of `cam_version`'s fields, excluding `cam_hash` itself — same
    sorted-key-JSON scheme as `compute_proposal_hash`. Deterministic and order-independent."""

    data = cam_version.model_dump(mode="json", exclude={"cam_hash"})
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
