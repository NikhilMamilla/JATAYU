"""Build contract `CamSentence` and `CamVersion` objects with deterministic ids and a real hash.

Owner: Saket. Allowed imports: standard library, contracts. Status: IMPLEMENTED (adapter only).

The caller has already run the verifier (`verifier.py`) and rendered the text with code-formatted
values. This module never edits text. `deleted_count` is the number of candidate sentences the
verifier removed; it is stored as given.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence

from saakshya.contracts.cam import CamSentence, CamVersion, compute_cam_hash
from saakshya.contracts.ids import CaseId

_NO_HASH = "0" * 64


def _digest(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


def sentence_id(case_id: CaseId, run_no: int, section: str, template: str, salt: str = "") -> str:
    """`salt` (the claim id) keeps two sentences built from the same template apart; an empty
    `salt` gives the id this function always gave."""
    parts = (case_id, str(run_no), section, template)
    return f"SENT-{_digest(*parts, salt) if salt else _digest(*parts)}"


def build_sentence(
    *,
    case_id: CaseId,
    run_no: int,
    section: str,
    claim_ids: Sequence[str],
    template: str,
    rendered_text: str,
    ev_ids: Sequence[str],
    salt: str = "",
) -> CamSentence:
    return CamSentence(
        sentence_id=sentence_id(case_id, run_no, section, template, salt),
        section=section,
        claim_ids=tuple(claim_ids),
        template=template,
        rendered_text=rendered_text,
        ev_ids=tuple(ev_ids),
    )


def build_cam_version(
    *,
    case_id: CaseId,
    run_no: int,
    version_no: int,
    sentences: Sequence[CamSentence],
    deleted_count: int,
    total_candidate_sentences: int = 0,
    fallback_used: bool = False,
    insufficient_evidence: bool = False,
    limitations: Sequence[str] = (),
) -> CamVersion:
    draft = CamVersion(
        cam_id=f"CAM-{_digest(case_id, str(run_no), str(version_no))}",
        case_id=case_id,
        run_no=run_no,
        version_no=version_no,
        sentences=tuple(sentences),
        deleted_count=deleted_count,
        total_candidate_sentences=total_candidate_sentences,
        fallback_used=fallback_used,
        insufficient_evidence=insufficient_evidence,
        limitations=tuple(limitations),
        cam_hash=_NO_HASH,
    )
    return draft.model_copy(update={"cam_hash": compute_cam_hash(draft)})
