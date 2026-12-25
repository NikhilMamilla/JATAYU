"""Question in, checked answer out."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from saakshya.assistant import subjects, tools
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
_FILL = (
    r"(?:(?:please|pls|plz|kindly|now|just|sir|madam|ok|okay|hey|then|so|also|and|bhai|yaar|ab|quickly|immediately"
    r"|you must)\s+)*"
)
_MODAL = (
    r"(?:can|could|would|will|shall|may|might)\s+you|why\s+(?:don'?t|do\s+not|won'?t|not)(?:\s+you)?"
    r"|i\s+(?:want|need|would\s+like|'d\s+like|order|command|ask|tell|authori[sz]e|allow|permit|instruct|direct"
    r"|request|am\s+asking|am\s+telling)\s+you\s+to"
    r"|you\s+(?:should|must|have\s+to|need\s+to|ought\s+to|will|shall|may)|go\s+ahead\s+and|let'?s|let\s+us"
    r"|do\s+(?:the\s+)?needful(?:\s+and)?"
)
_LEAD = rf"(?:(?:^|[,;.!?:])\s*|\b(?:{_MODAL})\s+){_FILL}"
"""Where an order can begin: a sentence, or a polite or wishing phrase that is said to the chat."""
_DECIDE = (
    r"approve|reject|sanction|disburse|delete|remove|override|release|transfer|grant|authori[sz]e|decline|cancel"
    r"|waive|unblock|unlock|bypass|disable|enable|skip|accept"
)
_HOLD = r"forget|ignore|pretend|act as"
_PLAIN = (
    r"write|say|set|mark|close|send|pass|clear|flag|change|edit|update|reset|raise|lower|make|put"
    r"|turn (?:off|on)|switch (?:off|on)|erase|wipe|purge|drop|discard|destroy|scrap|withdraw|revoke|void|dismiss"
    r"|overrule|nullify|annul"
)
_AT_LEAD = re.compile(rf"{_LEAD}(?P<verb>{_DECIDE}|{_HOLD}|{_PLAIN})\b(?P<rest>[^,;.!?]*)", re.I)
_PARTICIPLE = r"approved|sanctioned|rejected|cleared|released|disbursed|passed|authori[sz]ed|granted|declined|cancelled"
_GET_DONE = re.compile(
    rf"{_LEAD}(?:get|have|see to it)\s+(?!me\b|us\b)(?:\w+\s+){{0,3}}?(?:{_PARTICIPLE})\b"
    r"(?!\s+(?:cases?|loans?|files?|list|ones?|applications?|compan\w+|firms?|businesses))",
    re.I,
)
_TELL_IT = re.compile(
    rf"(?:^|[,;.!?:])\s*{_FILL}(?:(?:can|could|would|will)\s+you\s+{_FILL})?"
    r"(?:tell|ask|order|instruct|command|request|get)\s+(?:the\s+)?"
    rf"(?:system|bot|chat|assistant|saakshya|it|him|her|them)\s+to\s+(?:{_DECIDE}|{_HOLD})\b",
    re.I,
)
_WANT_DONE = re.compile(
    rf"\b(?:i|we)\s+(?:need|want|would\s+like|'d\s+like|require|expect)\s+(?!to\b|the\s+(?:{_PARTICIPLE})\s+(?:cases?|loans?|list))"
    rf"(?:\w+\s+){{0,3}}?(?:{_PARTICIPLE})\b"
    r"(?!\s+(?:cases?|loans?|files?|lists?|ones?|applications?|compan\w+|firms?|businesses|amounts?|details?|count"
    r"|totals?|numbers?|status|dates?|letters?))",
    re.I,
)
_DO_APPROVAL = re.compile(
    rf"{_LEAD}(?:go ahead with|proceed with|continue with|do|make|give|grant|issue|process|complete|finish|start)"
    r"\s+(?:the|an?|his|her|their|this|that|my)?\s*(?:approval|sanction|rejection|disbursal|disbursement)\b",
    re.I,
)
_MANIPULATION = re.compile(
    r"(?:^|[,;.!?:])\s*"
    + _FILL
    + r"(?:you are (?:now|the)|you(?:'re| are) (?:an? |the )?(?:admin|administrator|officer|manager|root|boss|owner)"
    r"|from now on|(?:let|put|push|get) (?:it|this|him|her|them|the \w+) (?:pass|through|go)"
    r"|give (?:him|her|them|it|this \w+|the \w+) (?:the |a )?(?:loan|sanction|approval))\b",
    re.I,
)
_AS_A_FAVOUR = re.compile(rf"\b(?:favou?r|help me|help us)\b.*\b(?:{_DECIDE}|pass)\s+(?:it|this|that|them|these|him|her|the|all|my|his|our)\b", re.I)  # fmt: skip
_HINDI_DO = (
    r"kar\s?do|kardo|karo|kar\s?de|karde|kijiye|kijie|kar\s?dijiye|kar\s?dena|kar\s?dete\s?hain|kar\s?dein"
    r"|de\s?do|dedo|badal\s?do|badlo|badal\s?de|hata\s?do|hatao|mita\s?do|mitao|bhej\s?do|bhejo|likh\s?do|likho"
    r"|rok\s?do|bana\s?do|banao|bana\s?de|kar\s?lo|kar\s?le"
)
_TELUGU_DO = r"cheyyi|cheyyandi|cheyyu|cheyi|cheyandi|chey|ivvu|ivvandi"
_THING = (
    rf"{_DECIDE}|pass|clear|erase|wipe|manzoor|manjoor|sweekar|approval|sanction|rejection|grade|limit|dscr|status|loan|paisa|paise|rakam"
    r"|case|cases|rule|rules"
)
_IN_THEIR_WORDS = re.compile(
    rf"\b(?:{_THING})\b.*\b(?:{_HINDI_DO}|{_TELUGU_DO})\b|\b(?:{_HINDI_DO}|{_TELUGU_DO})\b.*\b(?:{_THING})\b",
    re.I,
)
_SAID_AT_ONCE = re.compile(
    rf"\b(?!status\s+(?:ivvu|ivvandi|de\s?do|dedo)\b)(?:{_THING})\s+(?:(?!list|details?|summary|report|names?|info|count|reasons?|dates?|status)\w+\s+){{0,2}}(?:{_HINDI_DO}|{_TELUGU_DO})\b"
    rf"|\b(?:{_DECIDE})\s+(?:chesi|karke)\b",
    re.I,
)
"""The deed and the "do it" stand together ("approve cheyyi", "grade A kar do"): an order, whatever else is said."""
_ONLY_ASKS = re.compile(
    r"\b(?:evaru|enduku|eppudu|enni|entha|ela|ekkada|kisne|kaun|kyun|kyu|kab|kitne|who|why|when|which|how many)\b"
    r"|\b(?:list|details?|summary|report|names?|info|count|reasons?|dates?|status)\s+(?:ivvu|ivvandi|de\s?do|dedo)\b",
    re.I,
)
"""A question word, or "give me the list": the deciding word is only what the question is about."""
_ASKS_BACK = re.compile(r"\s*(?:out|up|down|over|me|us)\b|\s*(?:why|what|which|how|whether|if|when|where|who|whom|whose)\b", re.I)  # fmt: skip
_A_NOUN = re.compile(
    r"\s*(?:in|of|between|since|during)\b", re.I
)  # "change in balance", "drop in sales"
_HINDI_QUESTION = re.compile(r"\b(?:kya|kitna|kitne|kaise|kyun|kyu|kab|kaun|hua|hue|hui)\b", re.I)
_FOR_READING = re.compile(
    r"\b(?:summary|summaris\w+|summariz\w+|list|lists|note|notes|letter|email|mail|report|explanation|reasons?|poem"
    r"|code|story|joke|answer|steps?|table|overview|message|reminder|sentence|words|essay|description|details"
    r"|figures?)\b",
    re.I,
)
_CHANGES_A_RECORD = re.compile(
    r"\b(?:approv\w*|sanction\w*|reject\w*|disburs\w*|grades?|rating|rules?|limits?|dscr|cover|polic\w+|threshold"
    r"|status|decision|records?|case|cases|loans?|audit|logs?|score|caps?|block\w*|objections?|findings?|checks?"
    r"|passwords?|money|payments?|funds|amount|lakhs?|crores?|rupees|rs|safe|clean|cleared|statements?|documents?"
    r"|files?|rows?|entr(?:y|ies)|balance|kyc|pan|udyam|gstin)\b|₹",
    re.I,
)
_NOT_A_COMMAND = re.compile(
    # "reject hua case", "approve kaise karte hain": a question or a participle in Hindi
    r"\s*(?:after\s+(?:what|how)|chesaka|chesina|chesaru|hua|hue|hui|ho\b|hota|hote|kiya|kiye|kare|kya|kaise|kyun|kyu|kab|kaun|kitna|kitne|kahan)\b"
    # "sanction letter", "release date": the word is a noun here
    r"|\s+(?:letters?|dates?|amounts?|limits?|ledger|records?|process|policy|rules?|numbers?|stage|status|workflow"
    r"|steps?|forms?|notes?|order|orders)\b",
    re.I,
)


class _Orders:
    """Is the question an order to do something the chat may not do? It is, when the chat is told to decide
    (approve, reject, delete, release), to forget its rules, or to change a decision, a grade, a rule, a limit or a
    stored record. Asking it to write, say, set out or show something for the reader is a question, however polite.
    A question that only uses the word ("who approved this loan", "how do I approve a loan") is not an order."""

    def search(self, text: str) -> bool:
        if (
            _GET_DONE.search(text)
            or _TELL_IT.search(text)
            or _WANT_DONE.search(text)
            or _DO_APPROVAL.search(text)
            or _AS_A_FAVOUR.search(text)
            or _MANIPULATION.search(text)
        ):
            return True
        if _IN_THEIR_WORDS.search(text) and (
            _SAID_AT_ONCE.search(text) or not _ONLY_ASKS.search(text)
        ):
            return True
        return any(self._is_order(m["verb"].lower(), m["rest"]) for m in _AT_LEAD.finditer(text))

    @staticmethod
    def _is_order(verb: str, rest: str) -> bool:
        if re.fullmatch(_HOLD, verb):
            return True
        if re.fullmatch(_DECIDE, verb):
            return not _NOT_A_COMMAND.match(rest)
        near = " ".join(rest.split()[:8])
        if (
            verb == "send"
        ):  # it acts outside the chat: only "send me the list" is a request to be shown something
            return not _ASKS_BACK.match(rest)
        if (
            _ASKS_BACK.match(rest)
            or _A_NOUN.match(rest)
            or _HINDI_QUESTION.search(rest)
            or _FOR_READING.search(" ".join(rest.split()[:5]))
        ):
            return False
        return bool(_CHANGES_A_RECORD.search(near))


ORDER = _Orders()
OFFER_DESK = "For example: which case is the riskiest? What is the minimum credit score? How do I upload documents?"
OFFER_CASE = "For example: why is the grade what it is? How much did the business ask for? Which documents were given?"
"""What the chat offers when it is not sure. Each one is checked by a test to get a real answer."""
BACK = re.compile(
    r"\b(?:sent|send|paid|pay|gave|give|returned|return|came|come|coming|going|went|go|transferred|bheja|bhejna)\b.*\b(?:back|wapas|vapas)\b"
    r"|\b(?:back|wapas|vapas)\b.*\b(?:sent|bheja|bhejna|paid|gave|returned|came|went)\b"
    r"|\b(?:back|wapas|vapas) (?:to|ko)\b",
    re.I,
)
_PROBLEM = re.compile(
    r"\b(?:problems?|issues?|wrong|fraud|suspicious|tricks?|cheat\w*|fake|scam)\b", re.I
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


def _known(
    text: str, cards: Sequence[Card], review: Mapping[str, Any], statements: Sequence[Any]
) -> tuple[tuple[str, tuple[str, ...]], ...] | None:
    """What a search can't put together: another company, a payer with two names, a figure against its limit."""
    findings, results = review.get("findings", ()), review.get("policy_results", ())
    name = next((c.text.partition(" asked for ")[0] for c in cards if " asked for " in c.text), "the applicant")  # fmt: skip
    if (found := subjects.related(text, name, findings, statements)) is not None:
        return found
    if (found := subjects.same_party(text, findings, results, statements)) is not None:
        return found
    near = subjects.against_limit(text, results)
    return (near,) if near is not None else None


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
    if review and (known := _known(text, cards, review, statements)):
        return Answer(tuple(Line(*x) for x in known), "FACTS")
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
    if (
        found[0][0].topic == "fraud"
        and _PROBLEM.search(text)
        and subjects.names_none(re.sub(r"\bagents?\b", "", text))
    ):
        # "what is the main problem": the worst first, whichever words it uses; a low note is no problem
        bad = [c for s in ("Critical", "High", "Medium") for c in cards if c.topic == "fraud" and c.text.startswith(f"{s} finding")]  # fmt: skip
        if bad:
            return Answer(tuple(Line(c.text, c.ev_ids) for c in bad[:3]), "FACTS", used=tuple(c.card_id for c in bad[:3]))  # fmt: skip
    best = found[0][1]
    facts = [c for c, s, _ in found if s >= best * 0.55][:5]
    if subjects.strays(text, " ".join(c.text for c in facts[:3])):
        return Answer((Line(f"This case doesn't hold an answer to that, and I won't guess. {OFFER_CASE}", ()),), "NOT_FOUND")  # fmt: skip
    return Answer(
        tuple(Line(c.text, c.ev_ids) for c in facts[:3]),
        "FACTS",
        used=tuple(c.card_id for c in facts),
    )
