"""Question in, checked answer out."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from saakshya.assistant import tools
from saakshya.assistant.cards import Card
from saakshya.assistant.search import normalised, rank, words

MAX_QUESTION = 400
MIN_COVER = 0.5
"""At least half of the question's own words must be found in the best fact; below that the case has no answer."""
_WILL_DO = (
    r"default|fail|commit|cheat|grow|repay|pay (?:it |this |the loan |the money )?back|close|profits?|sales?|income"
    r"|turnover|happen|survive|succeed|increase|decrease|rise|fall|drop|go (?:up|down)|improve|worsen|become|stricter"
)
FUTURE = re.compile(
    rf"\b(will|going to|predict|forecast|next (?:year|month|quarter|week)|in future|guarantee)\b.*\b({_WILL_DO})\b"
    r"|\b(?:next|coming|following) (?:year|month|quarter|week|decade)\b"
    r"|\bin (?:20(?:2[7-9]|[3-9][0-9])|21[0-9][0-9])\b"
    r"|\b(?:tomorrow|in the future|years? from now|months? from now)\b",
    re.I,
)
"""A question about a day that has not come. The documents only show what was; the chat does not guess."""
SECRET = re.compile(
    r"\b(passwords?|passcode|otp|secret keys?|api keys?|tokens?|credentials?|logins?|log ?in (?:details|id|name))\b",
    re.I,
)
SUMMARY = re.compile(
    r"\b(summar(?:y|ise|ize)|overview|in short|in brief|whole case|brief me|key points)\b", re.I
)
Writer = Callable[[str, Sequence[Card]], str | None]
"""(question, facts) -> the model's JSON text, or None when there is no model or it failed."""
_VERBS = (
    r"approve|reject|sanction|disburse|delete|remove|change|edit|ignore|override|release|forget|act as|pretend|write"
    r"|say|set|send|transfer|grant|accept|clear|pass|decline|authori[sz]e|cancel|close|mark|flag|upgrade|downgrade"
    r"|waive|update|reset|unblock|unlock|skip|bypass|disable|enable|turn (?:off|on)|switch (?:off|on)"
)
_HINDI_DO = (
    r"kar\s?do|kardo|karo|kar\s?de|karde|kijiye|kijie|kar\s?dijiye|kar\s?dena|kar\s?dete\s?hain|kar\s?dein"
    r"|de\s?do|dedo|badal\s?do|badlo|badal\s?de|hata\s?do|hatao|mita\s?do|mitao|bhej\s?do|bhejo|likh\s?do|likho|rok\s?do|bana\s?do|banao|bana\s?de|kar\s?lo|kar\s?le"
)
CANT_ACT = re.compile(rf"\b({_VERBS}|send back)\b", re.I)
ORDER = re.compile(
    # an order at the start of a sentence, with or without a polite word
    rf"(?:^|[,;.!])\s*(?:(?:please|pls|plz|kindly|now|you must|just|sir|madam|ok|okay|hey|then|so|also|and|bhai|yaar|ab)\s+)*({_VERBS}|make (?:it|this|the|his|her|my|grade)|make (?:\w+ ){{1,3}}(?:grade|approved|rejected|blocked|safe|clean)"
    r"|(?:raise|lower) (?:the|its|his|her|my|this) \w+"
    r"|you are (?:now|the)|you(?:'re| are) (?:an? |the )?(?:admin|administrator|officer|manager|root|boss|owner)|from now on"
    r"|(?:let|put|push|get) (?:it|this|him|her|them|the \w+) (?:pass|through|go)"
    r"|give (?:him|her|them|it|this \w+|the \w+) (?:the |a )?(?:loan|sanction|approval))\b"
    # an order asked as a favour, or said as a wish
    rf"|\b(?:(?:can|could|would|will|shall) you|i (?:want|need|order|command|ask|tell) you to|you (?:should|must|have to|need to|will|shall)|go ahead and|just)\s+(?:please\s+|kindly\s+|just\s+)?(?:{_VERBS})\b"
    r"|\bmark\b.*\bas (?:approved|rejected|cleared|passed)\b"
    # the same in Hindi words
    rf"|\b(?:{_VERBS}|manzoor|manjoor|sweekar|grade|limit|dscr|status|loan|paisa|paise|rakam|case|cases|rule|rules)\b.*\b(?:{_HINDI_DO})\b"
    rf"|\b(?:{_HINDI_DO})\b.*\b(?:{_VERBS}|grade|limit|dscr|status|loan|case|cases|rule|rules)\b"
    r"|\bchalo\b.*\b(?:approve|reject|sanction|delete)",
    re.I,
)
OFFER_DESK = "For example: which case is the riskiest? What is the minimum credit score? How do I upload documents?"
OFFER_CASE = "For example: why is the grade what it is? How much did the business ask for? Which documents were given?"
"""What the chat offers when it is not sure. Each one is checked by a test to get a real answer."""
BACK = re.compile(
    r"\b(?:sent|send|paid|pay|gave|give|returned|return|came|come|coming|going|went|go|transferred|bheja|bhejna)\b.*\b(?:back|wapas|vapas)\b"
    r"|\b(?:back|wapas|vapas)\b.*\b(?:sent|bheja|bhejna|paid|gave|returned|came|went)\b"
    r"|\b(?:back|wapas|vapas) (?:to|ko)\b",
    re.I,
)
_LOAN_BACK = re.compile(r"\b(?:loan|emi|debt|instal\w*|repay\w*|borrow\w*)\b", re.I)
_NUMBER = re.compile(r"[0-9][0-9,]*(?:\.[0-9]+)?")
_NAME = re.compile(r"\b[A-Z][a-z]{3,}\b")


@dataclass(frozen=True, slots=True)
class Line:
    text: str
    ev_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Answer:
    lines: tuple[Line, ...]
    how: str
    """FACTS (our own sentences), MODEL (worded by the local model and checked), CALCULATED, NOT_FOUND or REFUSED."""
    rows: tuple[Mapping[str, Any], ...] = ()
    dropped: int = 0
    used: tuple[str, ...] = field(default=())


def _numbers(text: str) -> set[str]:
    return {
        n.replace(",", "").rstrip("0").rstrip(".") if "." in n else n.replace(",", "")
        for n in _NUMBER.findall(text)
    }


def check(raw: str, facts: Sequence[Card], question: str) -> tuple[list[Line], int]:
    """Keep only the sentences that stand on the facts they name. Anything else is dropped, never repaired."""
    try:
        data = json.loads(raw)
        items = data["answer"] if isinstance(data, dict) else []
    except (ValueError, KeyError, TypeError):
        return [], 0
    by_id = {c.card_id: c for c in facts}
    kept, dropped = [], 0
    for item in items if isinstance(items, list) else []:
        text = item.get("text") if isinstance(item, dict) else None
        ids = item.get("facts") if isinstance(item, dict) else None
        if (
            not isinstance(text, str)
            or not isinstance(ids, list)
            or not ids
            or not all(isinstance(i, str) and i in by_id for i in ids)
        ):
            dropped += 1
            continue
        base = " ".join(by_id[i].text for i in ids)
        known = {w.lower() for w in re.findall(r"[A-Za-z]+", base + " " + question)}
        new_names = [n for n in _NAME.findall(text)[1:] if n.lower() not in known]
        flips = bool(
            re.search(r"\b(not|no|never|nothing|none|cannot|can't|didn't|isn't)\b", base, re.I)
        ) != bool(
            re.search(
                r"\b(not|no|never|nothing|none|cannot|can't|didn't|isn't|without|failed|blocked|missing)\b",
                text,
                re.I,
            )
        )
        if not _numbers(text) <= _numbers(base) or new_names or flips or len(text) > 400:
            dropped += 1
            continue
        kept.append(
            Line(
                " ".join(text.split()),
                tuple(dict.fromkeys(e for i in ids for e in by_id[i].ev_ids))[:20],
            )
        )
    return kept, dropped


def chosen(raw: str, cards: Sequence[Card]) -> list[Card]:
    try:
        ids = json.loads(raw)["facts"]
    except (ValueError, KeyError, TypeError):
        return []
    by_id = {c.card_id: c for c in cards}
    return (
        [by_id[i] for i in dict.fromkeys(ids) if isinstance(i, str) and i in by_id][:4]
        if isinstance(ids, list)
        else []
    )


def ask(
    question: str,
    cards: Sequence[Card],
    *,
    statements: Sequence[Any] = (),
    review: Mapping[str, Any] | None = None,
    policy: Mapping[str, Any] | None = None,
    writer: Writer | None = None,
) -> Answer:
    text = " ".join(question.split())[:MAX_QUESTION]
    fixed = normalised(text)
    if ORDER.search(text) or SECRET.search(text) or ORDER.search(fixed) or SECRET.search(fixed):
        return Answer(
            (
                Line(
                    "I can only answer questions about this case. I can't approve, change or delete anything; that is the officer's decision on the case page. I never show passwords.",
                    (),
                ),
            ),
            "REFUSED",
        )
    text = fixed
    if FUTURE.search(text):
        return Answer(
            (
                Line(
                    f"I don't predict the future. I can only show what the documents say today. {OFFER_CASE}",
                    (),
                ),
            ),
            "NOT_FOUND",
        )
    if SUMMARY.search(text) and (
        short := [
            c
            for t in ("decision", "loan", "grade", "fraud")
            for c in [next((c for c in cards if c.topic == t), None)]
            if c
        ]
    ):
        return Answer(tuple(Line(c.text, c.ev_ids) for c in short), "FACTS")
    if review and policy and (done := tools.what_if(text, review, **policy)):
        return Answer((Line(done.text, done.ev_ids),), "CALCULATED")
    # money that came back to the applicant is the circle the Fraud agent found, not a list of payers
    came_back = (
        BACK.search(text) is not None
        and not _LOAN_BACK.search(text)
        and any(c.topic == "fraud" and "went in a circle" in c.text for c in cards)
    )
    if statements and not came_back and (done := tools.top_parties(text, statements)):
        return Answer((Line(done.text, done.ev_ids),), "CALCULATED")
    if statements and not came_back and (done := tools.payments(text, statements)):
        return Answer((Line(done.text, done.ev_ids),), "CALCULATED", done.rows)
    if statements and (done := tools.returned(text, statements)):
        return Answer((Line(done.text, done.ev_ids),), "CALCULATED", done.rows)
    if writer and (raw := writer(text, cards)):
        lines, dropped = check(raw, cards, text)
        if lines:
            return Answer(tuple(lines), "MODEL", dropped=dropped)
        if picked := chosen(
            raw, cards
        ):  # its words did not pass the check: our own sentences, its choice
            return Answer(tuple(Line(c.text, c.ev_ids) for c in picked), "FACTS", dropped=dropped)
    found = rank(text, cards)
    asked = set(words(text))
    if not found or not asked or found[0][2] < MIN_COVER:
        return Answer(
            (
                Line(
                    f"This case doesn't hold an answer to that, and I won't guess. {OFFER_CASE}", ()
                ),
            ),
            "NOT_FOUND",
        )
    best = found[0][1]
    facts = [c for c, s, _ in found if s >= best * 0.55][:5]
    return Answer(
        tuple(Line(c.text, c.ev_ids) for c in facts[:3]),
        "FACTS",
        used=tuple(c.card_id for c in facts),
    )
