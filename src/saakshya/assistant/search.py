"""Which facts answer the question: BM25 over the facts of this case, with everyday words joined to ours."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Collection, Sequence
from difflib import get_close_matches

from saakshya.assistant.cards import Card

_WORD = re.compile(r"[a-z0-9]+")
STOP = frozenset(
    [
        "a",
        "an",
        "the",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "do",
        "does",
        "did",
        "of",
        "to",
        "in",
        "on",
        "at",
        "for",
        "from",
        "by",
        "with",
        "and",
        "or",
        "it",
        "its",
        "this",
        "that",
        "these",
        "those",
        "what",
        "which",
        "who",
        "whom",
        "whose",
        "how",
        "when",
        "where",
        "there",
        "here",
        "i",
        "we",
        "you",
        "he",
        "she",
        "they",
        "me",
        "my",
        "our",
        "your",
        "their",
        "him",
        "her",
        "them",
        "can",
        "could",
        "will",
        "would",
        "should",
        "shall",
        "may",
        "might",
        "must",
        "have",
        "has",
        "had",
        "not",
        "no",
        "yes",
        "please",
        "tell",
        "show",
        "give",
        "explain",
        "about",
        "case",
        "any",
        "if",
        "so",
        "as",
        "say",
        "says",
        "said",
        "get",
        "got",
        "go",
        "goes",
        "make",
        "made",
        "see",
        "look",
        "now",
        "also",
        "just",
        "then",
        "than",
        "too",
        "very",
        "much",
        "many",
        "more",
        "most",
        "all",
        "some",
        "there",
        "they",
        "them",
        "we",
        "us",
        "need",
        "want",
        "know",
        "find",
        "found",
        "check",
        "checked",
        "happen",
        "happened",
        "mean",
        "means",
        "thing",
        "reason",
        "actually",
        "really",
        "business",
        "talari",
        "meruva",
        "palmora",
        "earlier",
        "did",
        "before",
        "after",
        "new",
        "year",
        "loan",
        "ok",
        "okay",
        "needed",
        "take",
        "taken",
        "kya",
        "hai",
        "ka",
        "ki",
        "ke",
        "ko",
        "kitna",
        "kitne",
        "kitni",
        "kaun",
        "apply",
        "applying",
        "possible",
        "able",
        "going",
        "diya",
        "diye",
        "gaye",
        "gaya",
        "gayi",
        "hue",
        "hua",
        "hui",
        "tha",
        "thi",
        "raha",
        "rahe",
        "rahi",
        "aaya",
        "aaye",
        "chahiye",
        "zaroori",
        "hi",
        "toh",
        "aur",
    ]
)
SAME = {
    "instalment": "emi",
    "installment": "emi",
    "cibil": "credit",
    "turnover": "sales",
    "income": "sales",
    "revenue": "sales",
    "refused": "blocked",
    "rejected": "blocked",
    "declined": "blocked",
    "stopped": "blocked",
    "denied": "blocked",
    "paper": "document",
    "file": "document",
    "form": "document",
    "firm": "business",
    "company": "business",
    "cheating": "fraud",
    "suspicious": "fraud",
    "fake": "fraud",
    "scam": "fraud",
    "wrong": "fraud",
    "risky": "risk",
    "repayment": "repay",
    "payback": "repay",
    "dscr": "cover",
    "age": "years",
    "old": "years",
    "rating": "grade",
    "marks": "points",
    "max": "maximum",
    "min": "minimum",
    "kyu": "why",
    "kyun": "why",
    "manga": "asked",
    "compulsory": "mandatory",
    "required": "mandatory",
    "customer": "payer",
    "buyer": "payer",
    "client": "payer",
    "hide": "hidden",
    "hid": "hidden",
    "hiding": "hidden",
    "concealed": "hidden",
    "conceal": "hidden",
    "invisible": "hidden",
    "unseen": "hidden",
}

HINGLISH: dict[str, str] = {
    "kaunsa": "which", "kaunsi": "which", "kaunse": "which", "konsa": "which", "konsi": "which", "konse": "which",
    "kis": "which", "kaun": "who", "kisne": "who", "kiska": "whose", "kiski": "whose", "kiske": "whose",
    "kisko": "whom", "kitne": "how many", "kitni": "how many", "kitna": "how much", "kab": "when",
    "kahan": "where", "kahaan": "where", "kyun": "why", "kyu": "why", "kyon": "why", "kaise": "how",
    "sabse": "most", "bada": "big", "badi": "big", "bade": "big", "chhota": "small", "chhoti": "small",
    "chota": "small", "choti": "small", "kam": "low", "zyada": "high", "jyada": "high",
    "paisa": "money", "paise": "money", "rupaye": "money", "rakam": "amount", "udhaar": "loan", "karza": "loan",
    "sab": "all", "saare": "all", "sabhi": "all", "wapas": "back", "vapas": "back", "bheja": "sent",
    "mila": "got", "mile": "got", "mili": "got", "galat": "wrong", "dhokha": "fraud", "nakli": "fake",
    "jhootha": "fake", "batao": "tell", "bataiye": "tell", "dikhao": "show", "dikhaiye": "show",
    "nahi": "not", "nahin": "not", "koi": "any", "agle": "next", "agla": "next", "saal": "year",
    "mahina": "month", "mahine": "month", "hoga": "will", "hogi": "will", "honge": "will",
    "manga": "asked", "maanga": "asked", "mangi": "asked", "maangi": "asked", "mange": "asked", "maange": "asked",
}  # fmt: skip
SUPERLATIVE: dict[str, str] = {
    "sabse chhota": "smallest", "sabse chota": "smallest", "sabse chhoti": "smallest", "sabse choti": "smallest",
    "sabse bada": "biggest", "sabse badi": "biggest", "sabse bade": "biggest", "sabse kam": "lowest",
    "sabse zyada": "highest", "sabse jyada": "highest", "sabse accha": "best", "sabse acha": "best",
    "sabse achha": "best", "sabse kharab": "worst", "sabse buri": "worst", "sabse risky": "riskiest",
    "sabse safe": "safest",
}  # fmt: skip
"""Everyday Hindi words in Latin letters, and the English word the search knows them by. Only words that are not
English words are here, so an English question is never changed."""


INTENT = (
    (
        re.compile(
            r"^(?!.*\b(?:loan|emi|debt|instal\w*|repay\w*|borrow\w*)\b).*(?:"
            r"\b(?:sent|send|paid|pay|gave|give|returned|return|came|come|coming|went|go|transferred)\b.*\bback\b"
            r"|\bback\b.*\b(?:sent|paid|gave|returned|came|went)\b|\bback (?:to|ko)\b)",
            re.I,
        ),
        "fraud",
        "circle fraud",
    ),
    (
        re.compile(
            r"^(?!.*\b(?:cash|bounce\w*|cheque|credit|cibil|bureau|balance|vintage|enquir\w*|utili[sz]ation|dpd|late|gst|dscr|cover|age|old|years?|abb|factor)\b)"
            r".*\b(?:(?:how (?:much|many)|what|total|overall|final|his|her|its|their)\s+(?:points?|marks?|score)"
            r"|(?:points?|marks?|score)\b.{0,12}\b(?:how (?:much|many)|got|get|scored|in all|total|overall))\b",
            re.I,
        ),
        "grade",
        "risk grade points score",
    ),
    (
        re.compile(
            r"\b(already|existing|current|running|other|old)\b.*\b(emis?|loans?|debts?|instal?lments?|borrow\w*)\b"
            r"|\b(loans?|emis?|debts?)\b.*\balready\b",
            re.I,
        ),
        "figures",
        "existing loan debt already",
    ),
    (
        re.compile(
            r"\b(asked|asks?|asking|requested|appl(?:y|ied)|wants?|wanted|manga)\b.*\b(for|loans?|amount|money|much)\b"
            r"|\b(loans?|amount|money|much|kitna)\b.*\b(asked|requested|appl(?:y|ied)|wanted|manga)\b",
            re.I,
        ),
        "loan",
        "asked",
    ),
    (
        re.compile(
            r"\b(month)\b.*\b(low\w*|high\w*|best|worst|good|bad|weak\w*|most|least|big\w*|small\w*)\b|\b(low\w*|high\w*|best|worst|weakest|biggest|smallest)\b.*\bmonth\b",
            re.I,
        ),
        "figures",
        "month highest lowest",
    ),
    (
        re.compile(
            r"\b(edited|tampered?|altered|modified|forged|changed|add(?:s|ing)? up)\b", re.I
        ),
        "fraud",
        "changed balance",
    ),
    (
        re.compile(
            r"\b(good (?:for|to)|worth|eligible|eligibility|suitable|fit for|trustworthy|safe)\b",
            re.I,
        ),
        "decision",
        "status decision",
    ),
    # a way of asking -> the topic it is about, with extra words that stand for it
    (
        re.compile(
            r"\b(what|which|anything|who)\b.*\b(stops?|prevents?|holds? (?:it|this) back|blocks?)\b",
            re.I,
        ),
        "decision",
        "blocked why",
    ),
    (
        re.compile(r"\b(missing|pending|not (?:given|uploaded|submitted))\b", re.I),
        "documents",
        "missing mandatory documents",
    ),
    (
        re.compile(
            r"\b(collect|ask (?:for|from)|no (?:loan|grade)|get from|bring|need from)\b", re.I
        ),
        "documents",
        "missing mandatory documents",
    ),
    (
        re.compile(
            r"\b(submitted|uploaded|received|given|which|what) (?:papers|documents|files)|\b(?:papers|documents|files) (?:were |are |was )?(?:submitted|uploaded|given|received)\b",
            re.I,
        ),
        "documents",
        "files given which documents",
    ),
    (
        re.compile(
            r"\b(moved?|rotat\w+|round|routed?)\b.*\b(money|funds|cash)\b|\b(money|funds)\b.*\b(moved?|rotat\w+|routed?)\b",
            re.I,
        ),
        "fraud",
        "circle fraud",
    ),
    (
        re.compile(
            r"\b(afford|enough|capacity|cover)\b.*\b(emi|pay|repay|debt|instal?lment|loan|cover)\b",
            re.I,
        ),
        "figures",
        "free cash cover debt after loan",
    ),
    (
        re.compile(r"\b(all|every)\b.*\b(rules?|checks?|polic(?:y|ies))\b.*\bpass", re.I),
        "rules",
        "policy rules passed",
    ),
    (
        re.compile(r"\b(dominat\w+|depend\w*|single (?:buyer|customer|payer))\b", re.I),
        "figures",
        "largest single payer",
    ),
    (re.compile(r"\b(msme|udyam)\b", re.I), "rules", "udyam registration valid"),
    (
        re.compile(
            r"\b(why|reason|y)\b.*\b(block|blocked|blocking|not approved?|can.?t (?:i )?approve|refus|reject|stop|declin)",
            re.I,
        ),
        "decision",
        "blocked why",
    ),
    (
        re.compile(
            r"\b(status|verdict|final result|outcome|safe to lend|should (?:i|we) (?:approve|give)|can (?:i|we) approve|override|senior|manager)\b",
            re.I,
        ),
        "decision",
        "status decision approve",
    ),
    (
        re.compile(
            r"\b(no grade|why .*(?:stop|not (?:run|start|finish))|pending|submit|left to give|incomplete|still need)",
            re.I,
        ),
        "documents",
        "missing mandatory documents",
    ),
    (
        re.compile(
            r"\b(loop|circular|circle|round.?trip|who all|companies involved|parties involved|proof|genuine|own money)\b",
            re.I,
        ),
        "fraud",
        "circle fraud",
    ),
    (
        re.compile(
            r"\b(roi|rate of interest|interest|tenure|emi|instal?lment|loan amount)\b", re.I
        ),
        "loan",
        "interest rate emi tenure",
    ),
    (
        re.compile(r"\b(rules?|policy)\b.*\b(fail|broken?|not pass|violat|breach)", re.I),
        "rules",
        "did pass failed rule",
    ),
    (
        re.compile(r"\b(how old|since how many|since when|years in|experience)\b", re.I),
        "rules",
        "years business vintage",
    ),
    (
        re.compile(
            r"\b(late|miss(?:ed)?|overdue|delay(?:ed)?|default(?:ed)?)\b.*\b(pay|payments?|loans?|emis?|history)\b",
            re.I,
        ),
        "grade",
        "late payment delay missed",
    ),
    (
        re.compile(
            r"\b(could not|couldn.?t|not (?:be )?(?:checked|verified)|unverified|unknown|limitation|don.?t know)\b",
            re.I,
        ),
        "missing",
        "not available missing checked",
    ),
    (
        re.compile(
            r"\b(without|excluding|actual|real|true)\b.*\b(money|income|sales|inflow|circle|fraud)\b",
            re.I,
        ),
        "figures",
        "without circle money",
    ),
    (re.compile(r"^\s*(score|grade|rating|points|marks)\W*$", re.I), "grade", "risk grade points"),
)


def normalised(question: str, keep: Collection[str] = ()) -> str:
    """The question with Hindi words in Latin letters put into the English ones the search knows. A word that is part
    of a company's name (`keep`) stays as it is."""
    for phrase, word in SUPERLATIVE.items():
        question = re.sub(rf"\b{phrase}\b", word, question, flags=re.I)
    return " ".join(
        HINGLISH.get(w.lower(), w) if w.lower() not in keep else w for w in question.split()
    )


def intent(question: str) -> tuple[str, str]:
    return next(
        ((topic, extra) for pattern, topic, extra in INTENT if pattern.search(question)), ("", "")
    )


def words(text: str) -> list[str]:
    out = []
    for w in _WORD.findall(text.lower()):
        if w in STOP:
            continue
        if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        for end in ("ing", "ed"):
            if len(w) > 6 and w.endswith(end):
                w = w[: -len(end)]
        if w in STOP:  # "gives" is "give", which says nothing
            continue
        out.append(SAME.get(w, w))
    if "maximum" in out and re.search(r"\bloans?\b", text, re.I):
        out.append("amount")  # "loan" alone says nothing here, the largest loan does
    return out


def _spelled(asked: set[str], known: Collection[str]) -> set[str]:
    """A long word that no fact holds, but one that is nearly the same does: a typing mistake."""
    long = [k for k in known if len(k) > 4]
    out = set()
    for w in asked:
        near = get_close_matches(w, long, 1, 0.84) if len(w) > 4 and w not in known else []
        out.add(near[0] if near else w)
    return out


def rank(
    question: str, cards: Sequence[Card], limit: int = 6, *, guess_topic: bool = True
) -> list[tuple[Card, float, float]]:
    """(fact, score, share of the question's words it holds), best first. `guess_topic`: read a case topic (loan,
    grade, fraud) out of the question first; off when the facts are rules and not one case."""
    topic, extra = intent(question) if guess_topic else ("", "")
    asked = set(words(extra)) if topic else set(words(question))
    if not asked or not cards:
        return []
    texts = [words(c.text) + words(c.keys) + words(c.topic) * 2 for c in cards]
    asked = _spelled(asked, {w for t in texts for w in t})
    average = sum(map(len, texts)) / len(texts)
    df = Counter(w for t in texts for w in set(t))
    scored = []
    for card, text in zip(cards, texts, strict=True):
        count, score = Counter(text), 0.0
        for w in asked & count.keys():
            idf = math.log(1 + (len(texts) - df[w] + 0.5) / (df[w] + 0.5))
            score += idf * count[w] * 2.2 / (count[w] + 1.2 * (0.25 + 0.75 * len(text) / average))
        coverage = len(asked & count.keys()) / len(asked)
        if score:
            score *= 2.5 if topic and card.topic == topic else 1
            scored.append((card, score * (0.4 + 0.6 * coverage), coverage))
    scored.sort(key=lambda x: (-x[1], int(x[0].card_id[1:])))
    return scored[:limit]
