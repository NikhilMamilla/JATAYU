"""CAM section planner and template renderer: claims in, verified sentences out.

Owner: Saket. Allowed imports: standard library, contracts, this package. Status: IMPLEMENTED
(W2-SK-05 part 2). No model: every sentence is a template whose placeholders are filled by code.

One candidate sentence per claim. Each one goes through `verifier.check_sentence` with origin
TEMPLATE; a sentence that fails any check is deleted and counted (`deleted`), never repaired.
Only a claim code in `lexicon.DECISION_ALLOWED_CLAIM_CODES` may carry decision words. The order is
fixed (sections in document order, then claim order) so the same claims give the same sentences.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from saakshya.agents.cam_writer import claims as c
from saakshya.agents.cam_writer import lexicon
from saakshya.agents.cam_writer.contract_adapter import build_sentence
from saakshya.agents.cam_writer.verifier import ReasonCode, RenderError, check_sentence, render
from saakshya.agents.cam_writer.words import values_in_words
from saakshya.contracts.cam import CamSentence, Claim
from saakshya.contracts.enums import FactBasis
from saakshya.contracts.ids import CaseId

SECTION_ORDER: Final = (
    c.SECTION_APPLICANT,
    c.SECTION_CASH_FLOW,
    c.SECTION_FRAUD,
    c.SECTION_CREDIT_RISK,
    c.SECTION_POLICY,
    c.SECTION_PROPOSAL,
    c.SECTION_OBJECTIONS,
    c.SECTION_MISSING,
)

TEMPLATES: Final[Mapping[str, str]] = {
    "CLAIM_REQUESTED_AMOUNT": "The business asked for {{AMOUNT}} over {{TENURE}} months.",
    "CLAIM_ABB": "The average bank balance is {{ABB}}.",
    "CLAIM_INFLOW_TREND": "On average, {{AVG_TURNOVER}} comes in each month.",
    "CLAIM_CASH_SHARE": "The share of deposits made in cash is {{CASH_SHARE}}.",
    "CLAIM_BOUNCES": "Returned cheques and mandates in the review period: {{BOUNCES}}.",
    "CLAIM_DSCR": "Before this loan, the cash covers the debt {{DSCR}} times.",
    "CLAIM_GST_BANK_RECON": "Money received in the bank is {{RATIO}} times the sales in the GST return.",
    "CLAIM_FRAUD_FLAG": (
        "The fraud checks found {{CODE}}. It rests on {{TXN_COUNT}} rows, which can be opened here."
    ),
    "CLAIM_NO_FRAUD_SIGNALS": "No fraud signals were raised by the checks that ran.",
    "CLAIM_RISK_GRADE": "The risk grade is {{GRADE}}.",
    "CLAIM_POLICY_PASS_SUMMARY": "{{PASS_COUNT}} of {{TOTAL}} policy rules passed.",
    "CLAIM_POLICY_FAIL": 'The rule "{{RULE}}" did not pass: found {{OBSERVED}}, needed {{LIMIT}}.',
    "CLAIM_PROPOSAL": (
        "We recommend that the officer consider {{AMOUNT}} over {{TENURE}} months "
        "with an installment of {{EMI}}."
    ),
    "CLAIM_BINDING_CONSTRAINT": "What limits the loan: {{CONSTRAINT}}.",
    "CLAIM_OBJECTION_OPEN": "Still open for the officer: {{CODE}}.",
    "CLAIM_OBJECTION_ANSWERED": "Answered in writing by the officer: {{CODE}}.",
    "CLAIM_MISSING_EVIDENCE": "Not available: {{WHAT}}.",
}
"""cam_design.md section 3, verbatim. No numerals or number words in the prose; every figure is a
placeholder."""

BLOCKED_PROPOSAL: Final = (
    "{{AMOUNT}} over {{TENURE}} months with an installment of {{EMI}} would fit the cash, but a hard rule "
    "did not pass, so this loan is blocked. It is not a recommendation."
)
"""Instead of the CLAIM_PROPOSAL template while a HARD objection is open: a memo never recommends a loan that nobody
can approve (decision 94)."""
BLOCKED_BY_OBJECTION: Final = (
    "{{AMOUNT}} over {{TENURE}} months with an installment of {{EMI}} would fit the cash, but an objection that "
    "nobody can answer away is open, so this loan is blocked. It is not a recommendation."
)
"""The same when every hard rule passed and the block is an objection of its own, such as a changed bank statement."""


@dataclass(frozen=True)
class DeletedSentence:
    claim_id: str
    claim_code: str
    reasons: tuple[ReasonCode, ...] | tuple[str, ...]


@dataclass(frozen=True)
class Planned:
    sentences: tuple[CamSentence, ...]
    total_candidates: int
    deleted: tuple[DeletedSentence, ...]

    @property
    def deleted_count(self) -> int:
        return len(self.deleted)


def _order(claim: Claim) -> int:
    return (
        SECTION_ORDER.index(claim.section) if claim.section in SECTION_ORDER else len(SECTION_ORDER)
    )


def plan_sentences(
    *,
    case_id: CaseId,
    run_no: int,
    claims: Sequence[Claim],
    resolves: Callable[[str], bool],
    templates: Mapping[str, str] = TEMPLATES,
    blocked: str | None = None,
) -> Planned:
    """Turn claims into verified sentences. `templates` is a parameter only so a test can hand in
    a tampered template and see it deleted. `blocked`: the text for the proposal when a HARD objection is open in this run."""
    if blocked and "CLAIM_PROPOSAL" in templates:
        templates = {**templates, "CLAIM_PROPOSAL": blocked}
    by_id = {claim.claim_id: set(claim.ev_ids) for claim in claims}
    claim_ev = {k: frozenset(v) for k, v in by_id.items()}
    kept: list[CamSentence] = []
    deleted: list[DeletedSentence] = []
    ordered = sorted(enumerate(claims), key=lambda item: (_order(item[1]), item[0]))
    for _, claim in ordered:
        template = templates.get(claim.claim_code)
        if template is None:
            deleted.append(DeletedSentence(claim.claim_id, claim.claim_code, ("NO_TEMPLATE",)))
            continue
        values = values_in_words(claim)
        result = check_sentence(
            template,
            values,
            [claim.claim_id],
            claim.ev_ids,
            claim_ev,
            resolves,
            missing_basis_claim_ids=(
                frozenset({claim.claim_id}) if claim.basis == FactBasis.MISSING else frozenset()
            ),
            allow_decision_words=claim.claim_code in lexicon.DECISION_ALLOWED_CLAIM_CODES,
            origin="TEMPLATE",
        )
        if not result.ok:
            deleted.append(DeletedSentence(claim.claim_id, claim.claim_code, result.reasons))
            continue
        try:
            text = render(template, values)
        except RenderError:
            deleted.append(DeletedSentence(claim.claim_id, claim.claim_code, ("RENDER_ERROR",)))
            continue
        kept.append(
            build_sentence(
                case_id=case_id,
                run_no=run_no,
                section=claim.section,
                claim_ids=[claim.claim_id],
                template=template,
                rendered_text=text,
                ev_ids=claim.ev_ids,
                salt=claim.claim_id,
            )
        )
    return Planned(sentences=tuple(kept), total_candidates=len(claims), deleted=tuple(deleted))
