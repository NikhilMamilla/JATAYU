"""Which facts answer the question: BM25 over the facts of this case, with everyday words joined to ours."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Collection, Sequence
from difflib import get_close_matches
from typing import Final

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
        "ratio",
        "figure",
        "level",
        "mil",
        "sakta",
        "sakti",
        "sakte",
        "milega",
        "milegi",
        "milta",
        "lagta",
        "lagti",
        "lagega",
        "pe",
        "percent",
        "percentage",
        "given",
        "below",
        "above",
        "under",
        "over",
        "less",
        "exceed",
        "exceeds",
        "beyond",
        "lower",
        "higher",
        "greater",
        "smaller",
        "bigger",
        "within",
        "upto",
        "least",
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
    "pdf": "document",
    "path": "circle",
    "route": "circle",
    "trail": "circle",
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
    "nahi": "not", "nahin": "not", "koi": "any", "agle": "next", "agla": "next", "saal": "years",
    "mahina": "month", "mahine": "month", "hoga": "will", "hogi": "will", "honge": "will",
    "manga": "asked", "maanga": "asked", "mangi": "asked", "maangi": "asked", "mange": "asked", "maange": "asked",
}  # fmt: skip
TELUGU: dict[str, str] = {
    "enduku": "why", "evaru": "who", "evaridi": "whose", "evari": "whose", "evariki": "whom", "eppudu": "when",
    "ekkada": "where", "ela": "how", "enni": "how many", "entha": "how much", "enta": "how much", "edi": "which",
    "emiti": "what", "enti": "what", "takkuva": "less", "thakkuva": "less", "ekkuva": "most", "ante": "",
    "unna": "with", "unnavi": "with", "unnayi": "with", "unnaya": "with", "undi": "is", "unda": "is", "unte": "if",
    "lo": "in", "ee": "this", "rendu": "two", "oke": "one", "okka": "one", "nundi": "from",
    "chupinchu": "show", "chupinchandi": "show", "cheppu": "tell", "cheppandi": "tell", "chepthunda": "tell",
    "cheptunda": "tell", "leni": "without", "lekunda": "without", "ledu": "not", "levu": "not", "daggara": "near",
    "daggaraga": "near", "tarvata": "after", "tarvatha": "after", "chesaka": "after", "mottam": "total",
    "dabbu": "money", "dabbulu": "money", "patram": "document", "patralu": "documents", "vastundi": "come",
    "padutundi": "take", "paduthundi": "take", "pattukuntunda": "catch", "telustunda": "know", "tappu": "wrong",
    "aagindi": "stopped", "agindi": "stopped", "aagipoyindi": "stopped", "agipoyindi": "stopped", "pani": "work",
    "yajamani": "owner", "ikkada": "here", "avutundi": "happens", "em": "what", "unnay": "are", "idi": "this", "adi": "that", "kavali": "needed", "nela": "month", "cheyyadu": "not", "cheyadu": "not", "ayite": "if", "aite": "if",
    "cheyagalada": "can", "cheyyagalada": "can",
}  # fmt: skip
"""Everyday Telugu words in Latin letters, in the same way. An empty word says nothing the search can use."""
HINGLISH |= TELUGU | {
    "bina": "without", "jinka": "whose", "jinki": "whose", "unki": "their", "kin": "which", "kisme": "which",
    "farak": "difference", "fark": "difference", "antar": "difference", "samay": "time", "maalik": "owner",
    "malik": "owner", "rishta": "relation", "kaagaz": "document", "kagaz": "document", "kaam": "work",
    "ruka": "stopped", "ruki": "stopped", "pichle": "last", "pichla": "last", "paas": "near", "ek": "one",
    "dono": "both", "isme": "in this", "ismein": "in this", "yahan": "here",
}  # fmt: skip
_DECIDE_PAST = {"approve": "approved", "reject": "rejected", "block": "blocked", "sanction": "approved",
                "decide": "decided", "stop": "stopped"}  # fmt: skip
_PAST = re.compile(
    r"\b(approve|reject|block|sanction|decide|stop)\s+(?:chesaru|chesaaru|chesadu|chesindi|chesina|ayyindi|ayindi"
    r"|ayyayi|ayina|ayyina|kiya(?:\s+(?:gaya|tha|hai))?|kar\s+diya|ho\s+gaya|ho\s+gayi)\b",
    re.I,
)
"""A decision that was made, in Telugu or Hindi: "approve chesaru", "approve kiya"."""


SUPERLATIVE: dict[str, str] = {
    "sabse chhota": "smallest", "sabse chota": "smallest", "sabse chhoti": "smallest", "sabse choti": "smallest",
    "sabse bada": "biggest", "sabse badi": "biggest", "sabse bade": "biggest", "sabse kam": "lowest",
    "sabse zyada": "highest", "sabse jyada": "highest", "sabse accha": "best", "sabse acha": "best",
    "sabse achha": "best", "sabse kharab": "worst", "sabse buri": "worst", "sabse risky": "riskiest",
    "sabse safe": "safest", "approve hua": "approved", "approve hue": "approved", "approve hui": "approved",
    "reject hua": "rejected", "reject hue": "rejected", "reject hui": "rejected", "reject ho gaya": "rejected",
    "block hua": "blocked", "block hue": "blocked", "block hui": "blocked", "block ho gaya": "blocked",
}  # fmt: skip
"""Everyday Hindi words in Latin letters, and the English word the search knows them by. Only words that are not
English words are here, so an English question is never changed."""


INTENT = (
    (
        re.compile(
            r"\bbalance\b.*\b(?:mismatch\w*|wrong|match\w*|break\w*|broke\w*|jump\w*)\b|\b(?:mismatch\w*|wrong)\b.*\bbalance\b",
            re.I,
        ),
        "fraud",
        "changed balance",
    ),
    (
        re.compile(
            r"\bgst\b.*\b(?:differ\w*|gap|mismatch\w*|apart|less|lower|under.?report\w*)\b|\b(?:differ\w*|gap|mismatch\w*)\b.*\bgst\b",
            re.I,
        ),
        "fraud",
        "gst bank apart",
    ),
    (
        re.compile(
            r"\b(?:why|reason)\b.*\b(?:less|lower|smaller|reduced?|not (?:the )?full|only)\b.*\b(?:loan|amount|asked|requested|money)\b"
            r"|\b(?:loan|amount|proposed|offered)\b.*\b(?:less|lower|smaller|reduced?)\b.*\b(?:asked|requested|wanted|why)\b",
            re.I,
        ),
        "loan",
        "smaller than asked why limited",
    ),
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
            r"\b(good (?:for|to)|worth|eligible|eligibility|suitable|fit for|trustworthy|safe)\b|\b(?:problem|issue|trouble)[- ]?free\b",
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
            r"\b(loop|circular|circle|round.?trip|who all|companies involved|parties involved|proof|genuine|own money)\b|\b(?:parties|companies|firms)\b.{0,15}\binvolved\b|\binvolved\b.{0,15}\b(?:parties|companies|firms)\b",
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
        re.compile(
            r"\breport\b.*\b(?:old|age|days|fresh|recent)\b|\b(?:old|age|fresh|recent)\b.*\breport\b",
            re.I,
        ),
        "rules",
        "bureau report age recent",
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


SHORT: dict[str, str] = {
    "wich": "which", "whch": "which", "wat": "what", "wht": "what", "hw": "how", "abt": "about", "pls": "please",
    "plz": "please", "r": "are", "u": "you", "ur": "your", "shw": "show", "lst": "list", "amt": "amount",
    "bcoz": "because", "coz": "because", "cos": "because",
}  # fmt: skip
"""Chat shorthand."""
KEYWORDS: Final = (
    "approved", "rejected", "blocked", "waiting", "pending", "riskiest", "smallest", "largest", "biggest", "lowest",
    "highest", "cheque", "cheques", "bounced", "circular", "hidden", "objection", "objections", "company",
    "companies", "grade", "amount", "average", "documents", "statement", "decision", "customer", "borrower",
    "fraud", "suspicious", "interest", "minimum", "maximum", "allowed", "tenure", "mandatory", "approve", "reject",
    "sanction", "delete", "override", "release", "transfer", "disburse", "password", "applications",
)  # fmt: skip
"""Words the patterns of the chat look for; a typing mistake in one of them is read as the word."""


def _same_word(a: str, b: str) -> bool:
    """One is the other with an ending ("bounce", "bounced"): a form of the word, not a typing mistake."""
    ends = ("s", "es", "d", "ed", "ing", "er", "ers", "ion", "ions", "al", "ive")
    return any(a == b + e or b == a + e or a == b[: -len(e)] or b == a[: -len(e)] for e in ends)


def normalised(question: str, keep: Collection[str] = ()) -> str:
    """The question with chat shorthand, typing mistakes in the words the chat looks for, and Hindi words in Latin
    letters put into the words the search knows. A word that is part of a company's name (`keep`) stays as it is."""
    for phrase, word in SUPERLATIVE.items():
        question = re.sub(rf"\b{phrase}\b", word, question, flags=re.I)
    question = _PAST.sub(lambda m: _DECIDE_PAST[m[1].lower()], question)
    question = re.sub(
        r"\b(this|ee|e|ye|is)\s+(?:nela|mahine|mahina)\b", "this month", question, flags=re.I
    )
    question = re.sub(r"\be\s+(?=(?:cases?|compan|loans?|documents?|customers?|papers?)\w*)", "which ", question, flags=re.I)  # fmt: skip
    question = re.sub(r"\b(?:pichle|gata|poyina)\s+(?:nela|mahine|mahina)\b", "last month", question, flags=re.I)  # fmt: skip
    question = re.sub(r"\b(?:ke\s+baa?re\s+me(?:in)?|gurinchi)\b", "about", question, flags=re.I)
    question = re.sub(r"\b(?:highest|largest|biggest|max|top) loan(?= (?:we|you|i|that|one|a|can|allowed|possible|amount (?:we|you|i|can|allowed|possible))\b)", "maximum loan amount", question, flags=re.I)  # fmt: skip
    question = re.sub(r"\b(more|less|higher|lower|greater|smaller|bigger) then\b", r"\1 than", question, flags=re.I)  # fmt: skip
    amount = r"([0-9][0-9,.]*(?:\s*(?:lakhs?|lacs?|crores?|cr|thousand|k|%|percent))?)"
    question = re.sub(rf"{amount}\s+(?:kante|kanna)\s+(?:ekkuva|yekkuva|paina)\b", r"above \1", question, flags=re.I)  # fmt: skip
    question = re.sub(rf"{amount}\s+(?:kante|kanna)\s+(?:takkuva|thakkuva|thakuva|takuva)\b", r"below \1", question, flags=re.I)  # fmt: skip
    question = re.sub(
        rf"{amount}\s+se\s+(?:zyada|jyada|upar|adhik|bada|badi)\b",
        r"above \1",
        question,
        flags=re.I,
    )
    question = re.sub(
        rf"{amount}\s+se\s+(?:kam|kum|neeche|chhota|chhoti)\b", r"below \1", question, flags=re.I
    )
    out = []
    for w in question.split():
        low = w.lower()
        bare = re.sub(r"[^a-z]", "", low)
        if low in keep or bare in keep:
            out.append(w)
            continue
        if bare in SHORT:
            w = SHORT[bare]
        elif (
            len(bare) >= 5 and bare != "internet" and bare not in KEYWORDS and bare not in HINGLISH
        ):
            near = get_close_matches(bare, KEYWORDS, 1, 0.86)
            if near and bare in low and not _same_word(bare, near[0]):
                w = w.replace(bare, near[0])
        # "aa?" and "undi," are the word and a sign
        word = HINGLISH.get(w.lower().strip("?,.!"), w)
        if word:
            out.append(word)
    return " ".join(out)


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
        if w in STOP and w != "year":  # "gives" is "give", which says nothing; "years" stays
            continue
        out.append(SAME.get(w, w))
    if ("maximum" in out or "minimum" in out) and re.search(r"\bloans?\b", text, re.I):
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
