"""The box "Tell the customer": the address, a draft in each language, and what was sent. Built from stored results.

An analyst sees only the messages that were sent, with a masked address: no drafts and no reasons."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final, Literal

from pydantic import Field

from saakshya.api.deps import AuthenticatedUser, Clock, Services
from saakshya.api.mailer import Mailer, Outcome
from saakshya.api.schemas import ApiModel, CaseStatus, Email, ReviewPacket, Role, UntrustedText
from saakshya.assistant.brief import build_brief
from saakshya.assistant.letters import LANGS, WARN, Lang, draft, main_reason
from saakshya.assistant.letters.en import REASONS
from saakshya.store.customer_messages import KIND, is_stale
from saakshya.store.repos.customer_messages import CustomerMessage, Kind

_ONE_LINE: Final = r"^[^\x00-\x1f\x7f\x85\u2028\u2029]*$"

SAYS: Final[dict[str, str]] = {
    "NOT_SET_UP": "E-mail is not set up on this computer. You can copy the text.",
    "FILE_OPEN": "Other people on this computer can read the file with the mail password, so it is not used. Tell the admin.",
    "NOT_ALLOWED": "This address is not on the list of addresses that may get a mail. Tell the admin.",
    "NOT_SENT": "Not sent. Try again.",
    "ACCOUNT": "The mail account did not accept us. Tell the admin.",
    "SERVER": "The connection to the mail server is not safe, so nothing was sent. Tell the admin.",
    "UNSURE": "We don't know if it was sent. Look into the mailbox before you try again.",
    "SENDING": "This message is being sent. Look again in a minute.",
}
"""What the officer reads. Never the text of a mail server."""


class ContactBody(ApiModel):
    email: Email | None = Field(description="Null takes the address away")


class ContactView(ApiModel):
    email: UntrustedText | None
    added_line: str | None = Field(description="What a mail to this address ends with, or null")


class SendBody(ApiModel):
    to: Email = Field(description="The address on the officer's screen. It must be the stored one")
    language: Lang
    subject: str = Field(min_length=1, max_length=150, pattern=_ONE_LINE)
    text: str = Field(min_length=1, max_length=5000)


class DraftView(ApiModel):
    language: Lang
    reason: str | None = Field(description="The key of the main reason, in a rejection")
    subject: str
    text: UntrustedText


class ReasonView(ApiModel):
    key: str
    text: str


class SentView(ApiModel):
    message_id: str
    state: Literal["SENT", "SENDING", "FAILED", "UNSURE"]
    note: str | None = Field(description="Why it was not sent, for the officer")
    language: Lang
    to: UntrustedText
    subject: UntrustedText
    text: UntrustedText
    by_name: str | None
    at: str


class MessageBoxView(ApiModel):
    kind: Kind | None = Field(description="What the case can tell the customer now, or null")
    can_send: bool = Field(description="An officer or admin")
    email: UntrustedText | None
    note: str | None = Field(description="Why no mail can be sent from here at all")
    added_line: str | None = Field(description="What a mail to this address ends with, or null")
    drafts: list[DraftView]
    reasons: list[ReasonView]
    reason: str | None = Field(description="The reason that fits what blocked the case")
    warn_words: list[UntrustedText] = Field(
        description="Words that may warn a dishonest customer, and the other companies of the case"
    )
    messages: list[SentView]


class SendResult(ApiModel):
    sent: bool
    note: str | None
    message: SentView | None


def _mask(address: str) -> str:
    name, _, domain = address.partition("@")
    return f"{name[:1]}•••@{domain}"


def sent_view(
    m: CustomerMessage, services: Services, clock: Clock, *, masked: bool = False
) -> SentView:
    state = "UNSURE" if is_stale(m, clock.now()) else m.status
    note = None if state == "SENT" else SAYS[m.problem or state] if state != "FAILED" else SAYS[m.problem or "NOT_SENT"]  # fmt: skip
    user = services.get_user_by_id(m.sent_by)
    return SentView(
        message_id=m.message_id,
        state=state,
        note=note,
        language=m.language,  # type: ignore[arg-type]
        to=_mask(m.to_address) if masked else m.to_address,
        subject=m.subject,
        text=m.body,
        by_name=user.username if user else None,
        at=m.finished_at or m.created_at,
    )


def message_box(
    services: Services, mailer: Mailer, clock: Clock, user: AuthenticatedUser, case_id: str
) -> MessageBoxView | None:
    case = services.get_case(case_id)
    if case is None:
        return None
    stored = services.list_messages(case_id)
    kind = KIND.get(CaseStatus(case.status))
    if user.role not in (Role.OFFICER, Role.ADMIN):
        return MessageBoxView(
            kind=kind,
            can_send=False,
            email=None,
            note=None,
            added_line=None,
            drafts=[],
            reasons=[],
            reason=None,
            warn_words=[],
            messages=[sent_view(m, services, clock, masked=True) for m in stored if m.status == "SENT"],
        )  # fmt: skip
    packet = services.get_review_packet(case_id)
    problem = mailer.problem()
    email = services.get_email(case_id)
    reason = main_reason(packet.model_dump(mode="json")) if kind == "REJECTED" and packet else None
    return MessageBoxView(
        kind=kind,
        can_send=True,
        email=email,
        note=SAYS[problem] if problem else None,
        added_line=mailer.added_line(email) if email else None,
        drafts=_drafts(services, case_id, kind, packet) if kind else [],
        reasons=[ReasonView(key=k, text=v[0]) for k, v in REASONS.items()] if kind == "REJECTED" else [],
        reason=reason or ("OTHER" if kind == "REJECTED" else None),
        warn_words=[*WARN, *_others(packet)] if kind else [],
        messages=[sent_view(m, services, clock) for m in stored],
    )  # fmt: skip


def _drafts(
    services: Services, case_id: str, kind: Kind, packet: ReviewPacket | None
) -> list[DraftView]:
    case = services.get_case(case_id)
    assert case is not None
    name = case.applicant_label or "Customer"
    out: list[DraftView] = []

    def add(lang: Lang, reason: str | None, made: tuple[str, str]) -> None:
        out.append(DraftView(language=lang, reason=reason, subject=made[0], text=made[1]))

    papers: Sequence[str] = ()
    if kind in ("SENT_BACK", "PAPERS"):
        work = services.get_workflow(case_id)
        papers = build_brief(
            case.model_dump(mode="json"),
            work.model_dump(mode="json") if work else {},
            packet.model_dump(mode="json") if packet else {},
        ).papers
    for lang in LANGS:
        if kind == "REJECTED":
            for reason in REASONS:
                add(lang, reason, draft("REJECTED", lang, name, reason=reason))
        elif kind == "APPROVED":
            if packet is not None:
                p = packet.proposal
                loan = {"amount_paise": p.amount_paise, "tenure_months": p.tenure_months, "rate_bps": p.rate_bp, "emi_paise": p.emi_paise}  # fmt: skip
                add(lang, None, draft("APPROVED", lang, name, loan=loan))
        else:
            add(lang, None, draft("SENT_BACK", lang, name, papers=papers))
    return out


def _others(packet: ReviewPacket | None) -> list[str]:
    """The other companies of a money circle: a letter must not name them."""
    found = (f.money_circle for f in packet.findings) if packet else ()
    return sorted({p.label for c in found if c for p in c.parties if not p.is_applicant})


def result_view(m: CustomerMessage, services: Services, clock: Clock) -> SendResult:
    view = sent_view(m, services, clock)
    return SendResult(sent=view.state == "SENT", note=view.note, message=view)


STATUS_OF: Final[dict[Outcome, Literal["SENT", "UNSURE", "FAILED"]]] = {
    "SENT": "SENT",
    "UNSURE": "UNSURE",
}
"""Every other outcome is a message that did not go out."""

__all__ = ["SAYS", "STATUS_OF", "ContactBody", "ContactView", "MessageBoxView", "SendBody", "SendResult", "message_box", "result_view"]  # fmt: skip
