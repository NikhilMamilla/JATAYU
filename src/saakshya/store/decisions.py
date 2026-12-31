"""`finalize_decision`: the approval invariant. THE SAFETY CORE. master.md 8.5.

Owner: Nikhil. Allowed imports: contracts, stdlib only.

Everything — the role check, the idempotency check, the freshness check, the blocker checks,
and (only if every check passes) the decision row, the ledger draft, the case status change,
and the audit event — happens inside ONE `BEGIN IMMEDIATE` transaction, exactly as master.md
8.5 specifies. This is what makes concurrent approval safe: a second caller racing the first
blocks at `BEGIN IMMEDIATE` until the first commits, then re-reads the case fresh inside its
own transaction and correctly finds it no longer `AWAITING_APPROVAL`.

A *rejected* attempt (wrong role, stale approval, a blocking objection, a duplicate
idempotency key with a different payload) still commits — the refusal itself, and the
`DECISION_REFUSED` audit event that records it, are not rolled back; only an unexpected
failure during the write phase is. This works because the transaction block never raises on a
business-rule refusal: it records the refusal (if any) in a local variable and exits normally
(so the transaction commits, audit event included), and the actual exception is raised only
after the `with` block has already committed.

Error-code mapping (`contracts.errors.ERROR_CATALOGUE`): `E-DEC-003` wrong role
or a disabled user, `E-DEC-004`
idempotency conflict, `E-DEC-001` stale approval (status/version/run_no/hashes, or, for APPROVE,
a stored loan or memo whose content no longer gives its hash), `E-DEC-002` an
open objection, `E-DEC-006` a failing or unknown HARD policy result (or none at all, or a rule of the
policy without a result), `E-DEC-007` APPROVE with a
cleared OVERRIDABLE objection and no `reason_text` (decisions log entry 23: this half of the
rule is store's job, not the contract's), `E-DEC-008` APPROVE by the person who opened the case
(CCR-012). Every refusal, `E-DEC-007` included, is recorded by
the same `DECISION_REFUSED` audit event below.
"""

from __future__ import annotations

import sqlite3
import uuid
from collections.abc import Collection

from saakshya.contracts.audit import ActorKind, AuditAction
from saakshya.contracts.cam import CamVersion, compute_cam_hash
from saakshya.contracts.decision import Decision, DecisionRequest
from saakshya.contracts.enums import (
    BlockerClass,
    CaseStatus,
    DecisionKind,
    ObjectionStatus,
    Role,
    RuleKind,
)
from saakshya.contracts.ports import Clock
from saakshya.contracts.proposal import LoanProposal, compute_proposal_hash
from saakshya.contracts.review import objection_blocks_approval
from saakshya.store import audit_chain, db
from saakshya.store.repos import cam_versions as cam_versions_repo
from saakshya.store.repos import cases, ledger_drafts, objections, policy_results, users
from saakshya.store.repos import decisions as decisions_repo
from saakshya.store.repos import proposals as proposals_repo


class RoleNotAllowedError(ValueError):
    """E-DEC-003: the actor may not submit a decision (only an active officer/admin)."""


class IdempotencyConflictError(ValueError):
    """E-DEC-004: `idempotency_key` was already used with a different request payload, or by
    another person."""


class StaleApprovalError(ValueError):
    """E-DEC-001: case status, case_version, run_no, proposal_hash or cam_hash no longer
    matches what the request was built against, or the stored content no longer gives its hash."""


class OpenCriticalObjectionError(ValueError):
    """E-DEC-002: an open objection blocks APPROVE."""


class PolicyBlockedError(ValueError):
    """E-DEC-006: a failing or unknown HARD policy result, or a missing one, blocks APPROVE."""


class ReasonTextRequiredError(ValueError):
    """E-DEC-007: APPROVE with a cleared OVERRIDABLE objection requires `reason_text`, per
    decisions log entry 23."""


class CreatorCannotApproveError(ValueError):
    """E-DEC-008: the person who opened the case may not APPROVE it (CCR-012)."""


_ERROR_TYPES: dict[str, type[ValueError]] = {
    "E-DEC-001": StaleApprovalError,
    "E-DEC-002": OpenCriticalObjectionError,
    "E-DEC-003": RoleNotAllowedError,
    "E-DEC-004": IdempotencyConflictError,
    "E-DEC-006": PolicyBlockedError,
    "E-DEC-007": ReasonTextRequiredError,
    "E-DEC-008": CreatorCannotApproveError,
}


def _matches_existing(existing: Decision, request: DecisionRequest, actor_user_id: str) -> bool:
    return (
        existing.decided_by == actor_user_id
        and existing.case_id == request.case_id
        and existing.kind == request.kind
        and existing.case_version == request.case_version
        and existing.run_no == request.run_no
        and existing.proposal_hash == request.proposal_hash
        and existing.cam_hash == request.cam_hash
        and existing.reason_text == request.reason_text
    )


def _was_edited(proposal: LoanProposal | None, cam_version: CamVersion | None) -> bool:
    """The content was changed in the database after its hash was made."""
    return (proposal is not None and compute_proposal_hash(proposal) != proposal.proposal_hash) or (
        cam_version is not None and compute_cam_hash(cam_version) != cam_version.cam_hash
    )


def finalize_decision(
    conn: sqlite3.Connection,
    clock: Clock,
    request: DecisionRequest,
    *,
    actor_user_id: str,
    request_id: str,
    required_rule_ids: Collection[str] = (),
) -> Decision:
    """`required_rule_ids` is every rule of the active policy; the store holds no rule list of its
    own. A caller that leaves it out (or could not load the policy) gets APPROVE refused."""
    result: Decision | None = None
    refusal_code: str | None = None
    refusal_message: str | None = None

    with db.transaction(conn):
        at = clock.now()

        # 1. An active user with the right role.
        user = users.get_by_id(conn, actor_user_id)
        if user is None or not user.active or user.role not in (Role.OFFICER, Role.ADMIN):
            refusal_code = "E-DEC-003"
            refusal_message = f"actor {actor_user_id!r} may not submit a decision"
        else:
            # 2. Idempotency.
            existing = decisions_repo.get_by_idempotency_key(conn, request.idempotency_key)
            if existing is not None:
                if _matches_existing(existing, request, actor_user_id):
                    result = existing
                else:
                    refusal_code = "E-DEC-004"
                    refusal_message = (
                        f"idempotency_key {request.idempotency_key!r} was already used with "
                        "a different payload or by another person"
                    )
            elif decisions_repo.get_for_run(conn, request.case_id, request.run_no) is not None:
                # A late or duplicate worker can resurrect an already-decided case back to
                # AWAITING_APPROVAL (DECISIONS_LOG, 2026-12-03) — `store.lifecycle`'s own
                # transition guards now refuse that resurrection at the source, but this check
                # is the second, independent backstop: a run that already has ANY decision
                # never gets a second one, even if the case's surface state looks fresh again.
                refusal_code = "E-DEC-001"
                refusal_message = (
                    f"case {request.case_id!r} run {request.run_no} already has a decision"
                )
            else:
                # 3. Freshness: status, case_version, run_no, proposal_hash, cam_hash.
                case = cases.get_case(conn, request.case_id)
                proposal = proposals_repo.latest_proposal(conn, request.case_id, request.run_no)
                cam_version = cam_versions_repo.latest_cam_version(
                    conn, request.case_id, request.run_no
                )
                stale = (
                    case is None
                    or case.status != CaseStatus.AWAITING_APPROVAL
                    or case.case_version != request.case_version
                    or case.current_run_no != request.run_no
                    or proposal is None
                    or proposal.proposal_hash != request.proposal_hash
                    or cam_version is None
                    or cam_version.cam_hash != request.cam_hash
                )
                if stale:
                    refusal_code = "E-DEC-001"
                    refusal_message = (
                        f"case {request.case_id!r} is not in the exact state request "
                        f"{request.idempotency_key!r} was built against"
                    )
                elif request.kind == DecisionKind.APPROVE and _was_edited(proposal, cam_version):
                    refusal_code = "E-DEC-001"
                    refusal_message = (
                        "the stored loan or memo no longer matches its own fingerprint"
                    )
                else:
                    assert case is not None
                    assert proposal is not None
                    assert cam_version is not None

                    # 4. Blockers, APPROVE only.
                    if request.kind == DecisionKind.APPROVE:
                        case_objections = objections.list_objections(
                            conn, request.case_id, request.run_no
                        )
                        results = policy_results.list_policy_results(
                            conn, request.case_id, request.run_no
                        )
                        # A run with no policy results at all has no HARD result to read: it counts
                        # as UNKNOWN and blocks, exactly like a failing one (W2-SK-10). So does a
                        # rule of the policy with no result: nobody knows how it would have come out.
                        no_policy_results = not results
                        hard_failed = no_policy_results or any(
                            r.kind == RuleKind.HARD and r.outcome in ("FAIL", "UNKNOWN")
                            for r in results
                        )
                        if cases.created_by(conn, request.case_id) == actor_user_id:
                            refusal_code = "E-DEC-008"
                            refusal_message = "the person who opened the case cannot APPROVE it"
                        elif any(objection_blocks_approval(o) for o in case_objections):
                            refusal_code = "E-DEC-002"
                            refusal_message = "an OPEN objection blocks APPROVE"
                        elif not proposal.sanctionable or proposal.amount_paise <= 0:
                            refusal_code = "E-DEC-006"
                            refusal_message = (
                                "a non-sanctionable or zero-amount proposal blocks APPROVE"
                            )
                        elif hard_failed:
                            refusal_code = "E-DEC-006"
                            refusal_message = (
                                "no policy results for this run block APPROVE"
                                if no_policy_results
                                else "a failing or unknown HARD policy result blocks APPROVE"
                            )
                        elif not required_rule_ids or not {r.rule_id for r in results}.issuperset(
                            required_rule_ids
                        ):
                            refusal_code = "E-DEC-006"
                            refusal_message = (
                                "a policy rule without a result, or an unknown rule list, "
                                "blocks APPROVE"
                            )
                        else:
                            cleared_overridable = any(
                                o.status == ObjectionStatus.CLEARED
                                and o.blocker_class == BlockerClass.OVERRIDABLE
                                for o in case_objections
                            )
                            if cleared_overridable and not request.reason_text:
                                refusal_code = "E-DEC-007"
                                refusal_message = (
                                    "APPROVE with a cleared OVERRIDABLE objection requires "
                                    "reason_text"
                                )

                    if refusal_code is None:
                        # 5. Write phase, still inside this same transaction.
                        decision = Decision(
                            decision_id=f"DEC-{uuid.uuid4().hex[:10].upper()}",
                            case_id=request.case_id,
                            kind=request.kind,
                            case_version=request.case_version,
                            run_no=request.run_no,
                            proposal_hash=request.proposal_hash,
                            cam_hash=request.cam_hash,
                            reason_text=request.reason_text,
                            idempotency_key=request.idempotency_key,
                            decided_by=actor_user_id,
                            decided_by_role=user.role,
                            decided_at=at,
                        )
                        new_status = {
                            DecisionKind.APPROVE: CaseStatus.APPROVED,
                            DecisionKind.REJECT: CaseStatus.REJECTED,
                            DecisionKind.SEND_BACK: CaseStatus.SENT_BACK,
                        }[request.kind]
                        ledger_status = (
                            "SANCTIONED" if request.kind == DecisionKind.APPROVE else "DRAFT"
                        )
                        decisions_repo.insert_decision(conn, decision)
                        ledger_drafts.insert_ledger_draft(
                            conn,
                            case_id=request.case_id,
                            run_no=request.run_no,
                            proposal_payload_json=proposal.model_dump_json(),
                            status=ledger_status,
                            at=at,
                        )
                        cases.update_case_status(
                            conn,
                            case_id=request.case_id,
                            status=new_status,
                            current_run_no=case.current_run_no,
                            at=at,
                        )
                        audit_chain.append_event(
                            conn,
                            action=AuditAction.DECISION_ACCEPTED,
                            actor_kind=ActorKind.USER,
                            actor_user_id=actor_user_id,
                            case_id=request.case_id,
                            run_no=request.run_no,
                            request_id=request_id,
                            at=at,
                        )
                        result = decision

        if refusal_code is not None:
            audit_chain.append_event(
                conn,
                action=AuditAction.DECISION_REFUSED,
                actor_kind=ActorKind.USER,
                actor_user_id=actor_user_id,
                case_id=request.case_id,
                run_no=request.run_no,
                error_code=refusal_code,
                request_id=request_id,
                at=at,
            )

    # Raised only after the `with` block above has already committed (see module docstring).
    if refusal_code is not None:
        raise _ERROR_TYPES[refusal_code](refusal_message)
    assert result is not None
    return result
