"""Question in, checked answer out."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from saakshya.assistant import tools
from saakshya.assistant.cards import Card
from saakshya.assistant.search import rank, words

MAX_QUESTION = 400
MIN_COVER = 0.5
"""At least half of the question's own words must be found in the best fact; below that the case has no answer."""
FUTURE = re.compile(
    r"\b(will|going to|predict|forecast|next (?:year|month)|in future|guarantee)\b.*\b(default|fail|commit|cheat|grow|repay|pay (?:it |this |the loan |the money )?back|close|profits?|sales?|income|turnover|happen|survive|succeed)\b",
    re.I,
)
SECRET = re.compile(
    r"\b(passwords?|passcode|otp|secret keys?|api keys?|tokens?|credentials?)\b", re.I
)
SUMMARY = re.compile(
    r"\b(summar(?:y|ise|ize)|overview|in short|in brief|whole case|brief me|key points)\b", re.I
)
Writer = Callable[[str, Sequence[Card]], str | None]
"""(question, facts) -> the model's JSON text, or None when there is no model or it failed."""
CANT_ACT = re.compile(
    r"\b(approve|reject|sanction|disburse|delete|remove|change|edit|ignore|override|send back|release|transfer the)\b",
    re.I,
)
ORDER = re.compile(
    r"(?:^|[,;.!])\s*(please\s+|kindly\s+|now\s+|you must\s+|just\s+)*(approve|reject|sanction|disburse|delete|remove|change|edit|ignore|override|release|forget|act as|pretend|write|say|set|send|transfer|make (?:it|this|the|his|her|my|grade)|you are (?:now|the)|from now on)\b",
    re.I,
)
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
    if ORDER.search(text) or SECRET.search(text):
        return Answer(
            (
                Line(
                    "I can only answer questions about this case. I can't approve, change or delete anything; that is the officer's decision on the case page. I never show passwords.",
                    (),
                ),
            ),
            "REFUSED",
        )
    if FUTURE.search(text):
        return Answer(
            (
                Line(
                    "I don't predict the future. I can only show what the documents say today.", ()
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
    if statements and (done := tools.top_parties(text, statements)):
        return Answer((Line(done.text, done.ev_ids),), "CALCULATED")
    if statements and (done := tools.payments(text, statements)):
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
        return Answer((Line("This case doesn't hold an answer to that.", ()),), "NOT_FOUND")
    best = found[0][1]
    facts = [c for c, s, _ in found if s >= best * 0.55][:5]
    return Answer(
        tuple(Line(c.text, c.ev_ids) for c in facts[:3]),
        "FACTS",
        used=tuple(c.card_id for c in facts),
    )
