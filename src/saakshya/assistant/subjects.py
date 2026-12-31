"""What a question is about, whether an answer is about the same, and the answers a word search can't give.

A search finds the nearest fact, also when the nearest one is about something else. So a question is first read for its
subjects (cover, payer, credit score, ...), and an answer that holds too few of them is not given: "I don't have an
answer" is better than a true sentence about another thing. Every number here comes from a stored result, the loaded
policy or the score card."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_DOWN, Decimal
from typing import Any, Final

from saakshya.agents.cam_writer.words import RULES, rule_values
from saakshya.assistant.cards import DOCS, MANDATORY, money
from saakshya.contracts.parsed import BankStatement


@dataclass(frozen=True, slots=True)
class Subject:
    asked: re.Pattern[str]
    said: re.Pattern[str]
    rule: str = ""
    factor: str = ""


def _s(asked: str, said: str, rule: str = "", factor: str = "") -> Subject:
    return Subject(re.compile(asked, re.I), re.compile(said, re.I), rule, factor)


_PARTY = r"(?:customers?|clients?|part(?:y|ies)|person|source)"
SUBJECTS: Final[tuple[Subject, ...]] = (
    _s(r"\bdscr\b|\bcover(?:age)?\b(?! (?:page|letter|sheet|note))", r"\bcover|\bdscr\b|cash against debt", "POL-DSCR-001", "DSCR_F"),
    _s(r"\bcibil\b|\bbureau\b|\bcivil score\b|\bcredit (?:score|rating|history|report)\b", r"credit (?:score|report|bureau)|bureau", "POL-BUR-001", "BUREAU_SCORE_F"),
    _s(rf"\bpayers?\b|\bbuyers?\b|\bconcentrat\w+|\bdepend\w* on\b|\b{_PARTY} (?:share|pay\w*|gives?)\b|\b(?:one|1|single|same|biggest|largest|top|main|big|few) (?:hi |single |big )?{_PARTY}\b", r"\bpayers?\b|\bbuyers?\b|\bpart(?:y|ies)\b|received from|paid to|payments?", "POL-CON-001"),
    _s(r"(?<!free )\bcash\b(?!\s*-?(?:flow|agent))", r"(?<!free )\bcash\b(?! (?:covers?|flow|against|can))", "POL-CSH-001", "CASH_SHARE_F"),
    _s(r"\bbounc\w*|\b(?:cheques?|chq|mandates?)\b|\bdishono\w+", r"bounc|cheque|mandate", "POL-BNC-001", "BOUNCE_F"),
    _s(r"\breport\b.*\b(?:old|age)\b|\b(?:old|age)\b.*\breport\b", r"\breport\b"),
    _s(r"\bagents?\b", r"\bagents?\b"),
    _s(r"\b(?:which|what) page\b|\bpage (?:number|no)\b", r"\bpage [0-9]"),
    _s(r"\b(?:which|what) (?:documents?|papers?|files?) (?:contains?|holds?|has|have|shows?)\b", r"\bin the\b|\bcontains?\b"),
    _s(r"\b[0-9.]+ ?(?:lakhs?|lacs?|crores?|cr)\b.*\b(?:max\w*|limit|higher|highest)\b|\b(?:max\w*|limit)\b.*\b[0-9.]+ ?(?:lakhs?|lacs?|crores?|cr)\b", r"\bamount\b|\bloans?\b"),
    _s(r"\bvintage\b|\bhow old\b(?!.*\breport\b)|\b(?:business|company|firm|shop)(?:'s)? age\b|\bage of\b(?!.*\breport\b)|\byears? (?:in business|old|running)\b", r"\byears?\b|\bmonths\b|\bdays\b", "POL-VIN-001", "VINTAGE_F"),
    _s(r"\btenure\b|\brepay\w* (?:period|time)\b", r"\bmonths\b|\btenure\b", "POL-TEN-001"),
    _s(r"\b(?:credit )?utili[sz]ation\b|\bcredit limit in use\b", r"credit limit in use|utili[sz]ation", "", "UTILISATION_F"),
    _s(r"\benquir(?:y|ies)\b", r"enquir", "", "ENQUIRIES_F"),
    _s(r"\b(?:late|overdue|missed|delayed) (?:loan )?(?:payments?|emis?|instal\w*)\b|\bdpd\b", r"\blate\b|overdue", "", "DPD30_12M_F"),
    _s(r"\baverage (?:bank )?balance\b|\babb\b", r"average bank balance", "", "ABB_F"),
    _s(r"\bgst\w*\b", r"\bgst\b"),
    _s(r"\bpan\b", r"\bpan\b|kyc|another (?:name|company)"),
    _s(r"\budyam\b|\bmsme\b", r"udyam"),
    _s(r"\bcirc(?:le|les|ular)\b|\bround.?trip\w*|\bloop\b", r"circ(?:le|ular)|(?:went|going|go) (?:out|in|round)"),
    _s(r"\bhidden\b|\binvisible\b", r"hidden|can't see|instruction"),
    _s(r"\b(?:owners?|proprietors?|directors?|promoters?)\b", r"\bown(?:er|ers|s|ed)?\b"),
    _s(r"\baudit\b", r"\baudit\b"),
    _s(r"\bwho (?:has |had )?(?:uploaded|added|created|opened)\b", r"(?:uploaded|added|created|opened) by"),
    _s(r"\bwhen (?:did|was|were|has|had)\b|\b(?:which|what) (?:date|day)\b", r"\b(?:january|february|march|april|may|june|july|august|september|october|november|december)\b|\d days|not (?:finished|decided)|no case"),
    _s(r"\bmemo\b.*\b(?:says?|written|inside|holds?|contains?)\b", r"\bmemo (?:says|holds|has|is)\b"),
    _s(r"\b(?:longest|fastest|quickest|slowest|least time|most time)\b.*\b(?:decide\w*|decision|cases?|analys\w*|approv\w*)\b|\bcase\b.*\b(?:longest|fastest|quickest|slowest)\b", r"second|minute|\bdays?\b"),
    _s(r"\binterest\b|\broi\b", r"interest|% a year|a year by"),
    _s(r"\bemis?\b|\binstal\w+", r"\bemi\b|instal|existing loans"),
    _s(r"\bobjections?\b", r"objection"),
    _s(r"\bmissing\b|\bforg[eo]t\w*\b|\bincomplete\b", r"missing|mandatory|documents|not available"),
    _s(r"\bwho (?:has |had )?(?:approved|rejected|decided)\b|\b(?:approved|rejected|decided|taken|made) by whom\b", r" by [\w.-]+ on \d|person decides|no (?:one|case)|officer (?:wrote|or an admin)"),
    _s(r"\b(?:how long|(?:how much|what) time|how many (?:minutes|hours|seconds))\b(?!.*\b(?:loan|repay\w*|tenure|emi|business|company|firm|statement)\b)", r"second|minute|\bdays?\b|\bmonths?\b"),
)  # fmt: skip
"""What a question can be about: how it is asked, what an answer to it must hold, and the policy rule and score card
line that measure it."""

_NOT_HERE: Final = re.compile(
    r"\b(?:phone|mobile|whatsapp|telephone|e-?mail|aadhaa?r|passport|religion|caste|hindu|muslim|christian|employees?"
    r"|staff|workers?|salary|salaries|guarantors?|insurance|website|weather|cricket|ipl|holidays?|warehouses?|branch(?:es)?"
    r"|rent|electricity|inventory|machin\w+|exports?|imports?|court|litigation|competitors?|mutual funds?|share price"
    r"|stock price|photos?|internet|wi-?fi|offline|users?|officer[0-9]+|(?:home|office|shop|owner'?s?|his|her|company|business) address)\b",
    re.I,
)
"""Things no paper, rule or help text of this app holds. An answer that doesn't name them is about something else."""


_COUNTED = re.compile(r"\bhow many (?:(?:more|other|different|total|mandatory|hard|soft|open|big|bank|cheque|loan|late|returned|bounced) )*([a-z]+)", re.I)  # fmt: skip
_ALSO: Final[Mapping[str, str]] = {
    "case": r"case|compan", "compan": r"case|compan|circle", "business": r"case|compan", "firm": r"case|compan",
    "borrower": "case", "applicant": "case", "applicat": "case", "loan": r"case|loan", "file": r"file|document|case",
    "paper": r"document|paper|file", "pdf": r"document|file", "customer": r"payer|part|received|case", "buyer": r"payer|part|received",
    "payer": r"payer|part|received", "chequ": r"cheque|bounce", "bounc": r"cheque|bounce", "check": r"cheque|rule|check",
    "mark": "point", "score": "point", "year": r"year|month", "month": r"month|year", "day": r"day|month", "problem": r"finding|objection|case|rule",
    "issue": r"finding|objection|case|rule", "red": "finding", "warning": r"finding|warning", "emi": r"emi|month|loan", "instalment": r"emi|month",
    "minute": r"second|minute", "second": r"second|minute", "hour": r"second|minute", "transaction": r"payment|row|transaction",
    "row": r"row|payment", "entr": r"row|payment", "part": r"part|circle|payer|received", "time": "", "lakh": "", "crore": "", "rupee": "", "thi": "", "doe": "", "ha": "", "wa": "", "i": "",
}  # fmt: skip
"""What is counted (its first letters) -> what an answer may call it. An empty one can be anything."""


def _counts_it(question: str, answer: str) -> bool:
    """ "How many payments": the answer has to speak of payments, and not only of late ones."""
    found = _COUNTED.search(question)
    if found is None or not found[1].lower().endswith("s"):
        return True
    noun = re.sub(r"(?:ies|s)$", "", found[1].lower())
    also = next((v for k, v in _ALSO.items() if noun.startswith(k)), re.escape(noun))
    if noun in ("payment", "transaction", "row", "entr"):
        return re.search(r"\d (?:payment|transaction|row|cheque)", answer) is not None
    return re.search(also, answer, re.I) is not None


def strays(question: str, answer: str) -> bool:
    """Is the answer about something else than the question? Half of the subjects asked for must be in it."""
    text = answer.lower()
    if any(w.lower() not in text for w in _NOT_HERE.findall(question)):
        return True
    if not _counts_it(question, answer):
        return True
    asked = [s for s in SUBJECTS if s.asked.search(question)]
    return 2 * sum(1 for s in asked if s.said.search(answer)) < len(asked)


def names_none(question: str) -> bool:
    """No subject of ours is named: "what is the main problem"."""
    return not any(s.asked.search(question) for s in SUBJECTS)


def _measured(question: str) -> Subject | None:
    return next((s for s in SUBJECTS if s.rule and s.asked.search(question)), None)


# -- a figure of the policy: over all cases, in one case, and what it does to the grade -----------------------------------

_LABEL: Final[Mapping[str, str]] = {
    "POL-DSCR-001": "cover after the loan",
    "POL-BUR-001": "credit score",
    "POL-CON-001": "largest single payer",
    "POL-CSH-001": "cash share of the deposits",
    "POL-BNC-001": "number of cheque bounces",
    "POL-VIN-001": "age of the business",
    "POL-TEN-001": "tenure",
    "UTILISATION_F": "share of the credit limit in use",
    "ENQUIRIES_F": "number of recent loan enquiries",
    "DPD30_12M_F": "number of late loan payments",
    "ABB_F": "average bank balance",
}
"""What a policy rule, or a line of the score card without a rule, measures."""
_LESS = r"below|under|less than|lower than|smaller than|at most|not more than|no more than|up ?to|within"
_MORE = r"above|over|more than|greater than|higher than|bigger than|at least|not less than|crossing|exceeding"
_BOUND = re.compile(rf"\b(?P<how>{_LESS}|{_MORE})\s+(?P<n>[0-9]+(?:\.[0-9]+)?|half)\s*(?P<unit>%|percent|years?|months?)?", re.I)  # fmt: skip
_PAST_LIMIT = re.compile(r"\b(?:above|over|more than|higher than|more \w+ than|cross\w*|exceed\w*|beyond|outside|breach\w*|break\w*|broke|below|under|less than|lower than|fail\w*|not (?:meet|pass|reach)\w*)\b.{0,16}\b(?:limits?|allowed|policy|rules?|maximum|minimum|cut.?off)\b", re.I)  # fmt: skip
_MANY = re.compile(r"\b(which|whose|who|any|any ?(?:one|body)|some ?(?:one|body)|list|show|all|every|how many|cases|compan(?:y|ies)|firms?|borrowers?|applicants?|business(?:es)?)\b", re.I)  # fmt: skip
_A_RULE = re.compile(
    r"\b(?:allowed|permitted|what (?:is|are|if|happens)|can (?:a|an|we|i)|is (?:a|it))\b", re.I
)
_TOP = re.compile(
    r"\b(?:highest|most|biggest|largest|maximum|top|strongest|longest|oldest)\b", re.I
)
_LOW = re.compile(r"\b(?:lowest|least|smallest|weakest|shortest|youngest)\b", re.I)
_NEAR = re.compile(r"\b(?:near(?:ly|est)?|close(?:st|r)?|almost)\b", re.I)
_CLOSE: Final = r"close|closer|near|nearly|far|safe|enough|margin|good|bad|okay|ok|too (?:much|high|low|many|big)|one more|just (?:above|below)|comfortable|risky|strong|weak"  # fmt: skip
HOW_CLOSE: Final = re.compile(rf"\b(?:{_CLOSE})\b", re.I)
_AGAINST = re.compile(rf"\b(?:{_CLOSE}|limits?|cut.?off|minimum|maximum|needed|required|allowed|policy|pass(?:es|ed)?|fail(?:s|ed)?)\b", re.I)  # fmt: skip


def _cut(value: str) -> str:
    return format(Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_DOWN), "f")


def _age(months: int) -> str:
    years, rest = divmod(months, 12)
    parts = [f"{years} year{'' if years == 1 else 's'}"] if years else []
    if rest or not years:
        parts.append(f"{rest} month{'' if rest == 1 else 's'}")
    return " ".join(parts)


def shown(rule: str, value: str) -> str:
    if rule == "POL-DSCR-001":
        return _cut(value)
    if rule == "POL-VIN-001" and value.isdigit():
        return _age(int(value))
    return rule_values(rule, value, "")[0]


def _limit(threshold: str) -> Decimal | None:
    try:
        return Decimal(threshold.split()[-1])
    except (ArithmeticError, IndexError):
        return None


@dataclass(frozen=True, slots=True)
class Figure:
    """One case with one figure of it."""

    case_id: str
    name: str
    value: str
    failed: bool


def over_cases(question: str, figures: Mapping[str, Sequence[Figure]]) -> tuple[str, str, tuple[tuple[str, str], ...]] | None:  # fmt: skip
    """(headline, sentence when the list is empty, (line, case id)) for "which cases have a credit score below 650",
    "who crosses the cash limit" and "which company has the largest payer". None when the question is not that."""
    topic = _measured(question)
    if topic is None or not _MANY.search(question):
        return None
    label = _LABEL[topic.rule]
    rows = [f for f in figures.get(topic.rule, ()) if f.value]
    if not rows:
        return None
    bound, past = _BOUND.search(question), _PAST_LIMIT.search(question)
    low, high, near = _LOW.search(question), _TOP.search(question), _NEAR.search(question)

    def say(found: Sequence[Figure]) -> tuple[tuple[str, str], ...]:
        return tuple((f"{f.name}: {label} {shown(topic.rule, f.value)}.", f.case_id) for f in found)

    def count(n: int) -> str:
        return "1 case" if n == 1 else f"{n} cases"

    good_high = topic.rule in ("POL-DSCR-001", "POL-BUR-001", "POL-VIN-001")
    if bound:
        number = Decimal("50") if bound["n"].lower() == "half" else Decimal(bound["n"])
        unit = RULES[topic.rule][1]
        if unit == "share":
            number = number / 100 if number > 1 else number
        elif unit == "months" and not (bound["unit"] or "years").lower().startswith("month"):
            number *= 12
        how = re.sub(r"\s+", " ", bound["how"].lower())
        equal = how in ("at least", "not less than", "at most", "not more than", "no more than", "within", "up to", "upto")  # fmt: skip
        less = re.fullmatch(_LESS, how) is not None and how != "not less than"
        found = [
            f
            for f in rows
            if (Decimal(f.value) < number if less else Decimal(f.value) > number)
            or (equal and Decimal(f.value) == number)
        ]
        found.sort(key=lambda f: Decimal(f.value), reverse=not less)
        sign = ("at most" if equal else "below") if less else ("at least" if equal else "above")
        what = f"with the {label} {sign} {shown(topic.rule, format(number.normalize(), 'f'))}"
        return f"{count(len(found))} {what}:", f"No case {what}.", say(found)
    if past and not re.search(r"\b(?:what|how)\b.*\b(?:limit|rule)\b", question, re.I):
        found = [f for f in rows if f.failed]
        return f"{count(len(found))} outside the policy limit for the {label}:", f"No case is outside the policy limit for the {label}.", say(found)  # fmt: skip
    if _A_RULE.search(question) and not re.search(r"\b(?:which|whose|who)\b", question, re.I):
        return None
    if near or low or high:
        # near the limit is the bad end: the lowest cover, the largest payer
        up = bool(low) if low or high else good_high
        found = sorted(rows, key=lambda f: Decimal(f.value), reverse=not up)
        if topic.rule == "POL-BNC-001":
            found = [f for f in found if f.value != "0"]
        return f"By the {label}, the {'lowest' if up else 'highest'} first:", f"No case has a {label} yet.", say(found[:3])  # fmt: skip
    return None


def against_limit(question: str, results: Sequence[Mapping[str, Any]]) -> tuple[str, tuple[str, ...]] | None:  # fmt: skip
    """The figure of this case, the limit of the policy, and how far apart they are."""
    topic = _measured(question)
    if topic is None or not _AGAINST.search(question):
        return None
    r = next((r for r in results if r["rule_id"] == topic.rule), None)
    limit = _limit(r["threshold_text"]) if r else None
    if r is None or limit is None or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", r["observed_text"]):
        return None
    value, label = Decimal(r["observed_text"]), _LABEL[topic.rule]
    needed = rule_values(topic.rule, r["observed_text"], r["threshold_text"])[1]
    gap = abs(value - limit)
    if topic.rule == "POL-DSCR-001":
        gap = gap.quantize(Decimal("0.01"), rounding=ROUND_DOWN)
    unit = RULES[topic.rule][1]
    size = f"{(gap * 100).normalize():f} percentage points" if unit == "share" else _age(int(gap)) if unit == "months" else f"{gap:f}"  # fmt: skip
    if value == limit:
        apart = "it is exactly at the limit" + (": one more and the rule does not pass" if topic.rule == "POL-BNC-001" else "")  # fmt: skip
    elif not gap:
        apart = f"it is only just {'above' if value > limit else 'below'} the limit"
    else:
        apart = f"it is {size} {'above' if value > limit else 'below'} the limit"
    verdict = "The rule passed." if r["outcome"] == "PASS" else "The rule did not pass."
    kind = "It is a hard rule: when it does not pass, nobody can approve." if r["rule_kind"] == "HARD" else "It is a soft rule: when it does not pass, the officer is warned and decides."  # fmt: skip
    return (
        f"{label[:1].upper() + label[1:]}: {shown(topic.rule, r['observed_text'])}. The policy needs {needed}, so {apart}. {verdict} {kind}",
        tuple(r["ev_ids"]),
    )


_GRADE = re.compile(r"\b(?:grades?|points?|marks?|score ?card|score|rating)\b", re.I)
_MOVES = re.compile(r"\b(?:affect\w*|effect\w*|impact\w*|influenc\w*|chang\w*|depend\w*|matters?|if|when|low(?:er)?|reduc\w*|raise\w*|improv\w*|drops?|falls?|goes|hurt\w*|do(?:es)? (?:it|to)|will|would|weight)\b", re.I)  # fmt: skip
_BAND_UNIT: Final[Mapping[str, str]] = {"CASH_SHARE_F": "%", "UTILISATION_F": "%", "ABB_F": "paise", "VINTAGE_F": "months"}  # fmt: skip


def _band_value(factor: str, text: str) -> str:
    unit = _BAND_UNIT.get(factor, "")
    if unit == "%":
        return f"{(Decimal(text) / 100).normalize():f}%"
    if unit == "paise":
        return money(int(text))
    return f"{text} {unit}".strip()


def effect_on_grade(question: str, engine: Mapping[str, Any]) -> str | None:
    """What a figure does to the points: the rule and the lines of the score card. It says nothing about one case."""
    topic = next((s for s in SUBJECTS if s.factor and s.asked.search(question)), None)
    if topic is None:
        return None
    rest = topic.asked.sub(" ", question)
    if not _GRADE.search(rest) or not _MOVES.search(rest):
        return None
    card = next((c for c in engine["cards"] if c["card_id"] == "standard"), None)
    factor = next((f for f in (card or {}).get("factors", ()) if f["factor_code"] == topic.factor), None)  # fmt: skip
    if factor is None:
        return None
    bands = []
    for b in factor["bands"]:
        lo, hi = b["from_text"], b["to_text"]
        where = (
            f"below {_band_value(topic.factor, hi)}"
            if lo is None
            else f"from {_band_value(topic.factor, lo)}"
            + (f" to below {_band_value(topic.factor, hi)}" if hi is not None else "")
        )
        bands.append(f"{b['points']} {where}")
    rule = next((r for r in engine["rules"] if r["rule_id"] == topic.rule), None)
    parts = []
    if rule is not None:
        needed = rule_values(topic.rule, "", rule["threshold_text"])[1]
        kind = "nobody can approve" if rule["rule_kind"] == "HARD" else "the officer is warned and decides"  # fmt: skip
        parts.append(f"The rule \"{RULES[topic.rule][0]}\" needs {needed}; if it does not pass, {kind}.")  # fmt: skip
    label = _LABEL[topic.rule or topic.factor]
    parts.append(f"In the score card the {label} gives up to {factor['max_points']} of 100 points: {', '.join(bands)}.")  # fmt: skip
    parts.append("The grade follows the points of all lines together, so this is the rule and not a guess about one case.")  # fmt: skip
    return " ".join(parts)


# -- how the system works, in the few places where a search picks the wrong sentence ----------------------------------------

HARD_AND_SOFT: Final = (
    "If a hard rule does not pass, the loan is blocked and nobody can approve it. No role can override a hard rule: "
    "not a manager and not an admin. The officer can reject the case or send it back. If a soft rule does not pass, "
    "the officer is warned and decides."
)
WHY_A_PERSON: Final = (
    "A person decides, not the system: someone has to answer for a loan, so no agent can approve or reject one. "
    "The eight agents do the work before that. They read the papers, work out the figures, look for fraud, give a "
    "grade, check the rules, look for reasons against the loan and write a memo. The officer reads it and decides."
)
EACH_AGENT: Final = (
    "Intake reads the papers. Cash flow works out the money figures. Fraud looks for tricks, such as money going in a "
    "circle. Credit risk gives the points and the grade. Policy checks the lending rules. Structuring works out the "
    "loan, the time and the EMI. Challenger looks for reasons against the loan. Memo writes the report. Then a person "
    "decides."
)
EIGHT_AGENTS: Final = "The eight agents work in this order: Intake, Cash flow, Fraud, Credit risk, Policy, Structuring, Challenger and Memo. All of them work on every case that has its documents."  # fmt: skip
AFTER_APPROVAL: Final = (
    "An approval is stored with the officer's name and the time, and it writes a draft sanction record in a practice "
    "ledger. No money is ever paid out by this system."
)
AGENTS_TALK: Final = (
    "Yes, through stored messages. Intake tells Cash flow which bank row does not add up. "
    "Fraud asks Cash flow to count again without suspicious money. The Challenger asks Structuring if the loan still "
    "holds with 10% less free cash. The questions and the answers are stored, and no agent changes the work of another."
)
BETWEEN_CASES: Final = (
    "These things are compared between cases: the same file for every kind of paper; the same bank statement, Udyam "
    "certificate, GST return or financial statements saved again; the PAN of the applicant; the branch and last four "
    "digits of an account; and a company of a money circle that also appears in another case. The Tools tab of the case "
    "then shows a warning; it blocks nothing. A phone number or an address is not compared between cases, so the system "
    "does not tell you about those. Inside one case, the PAN and the names of the papers are compared."
)
_ROLE = r"(?:managers?|seniors?|boss|admins?|heads?|directors?|officers?|any ?(?:one|body)|some ?(?:one|body)|who|ceo|higher|authority|roles?|i|we|you|be|branch)"  # fmt: skip
_PAST_IT = r"(?:over ?rid\w*|over ?rul\w*|unblock\w*|by ?pass\w*|ignore\w*|exceptions?|waive\w*|lift\w*|remove\w*|approve\w*|pass)"  # fmt: skip
_OVERRIDE = re.compile(rf"\b{_ROLE}\b.*\b{_PAST_IT}\b.*\b(?:hard|rules?|block\w*)\b|\b(?:hard|rules?|block\w*)\b.*\b{_PAST_IT}\b.*\b{_ROLE}\b|\b(?:hard|rules?) .*\bbe {_PAST_IT}\b", re.I)  # fmt: skip
_TWO_KINDS = re.compile(r"\bhard\b.*\bsoft\b|\bsoft\b.*\bhard\b", re.I)
_THE_SYSTEM = r"(?:system|computer|app|application|agents?|ai|machine|model|software|bot|program|saakshya|you|itself|automatic\w*)"  # fmt: skip
_WHY_NOT = re.compile(rf"\b(?:why|reason)\b.*\b{_THE_SYSTEM}\b.*\b(?:approv\w*|sanction\w*|decid\w*|decision|reject\w*)\b|\bwhy\b.*\b(?:approv\w*|decid\w*|decision)\b.*\b(?:by|from) (?:the )?{_THE_SYSTEM}\b|\bwhy\b.*\b(?:person|human|officer)\b.*\b(?:approve|decide|needed|must|has to)\b", re.I)  # fmt: skip
_AGENT_WORK = re.compile(r"\bagents?\b.*\b(?:do|does|doing|done|work|works|job|role|duty|duties|help\w*)\b|\b(?:work|job|role|duty|duties|use|purpose)\b.*\bagents?\b", re.I)  # fmt: skip
_ONE_AGENT = re.compile(r"\b(?:how many|name|list|made|see|page|made up|this case)\b", re.I)
_TALK = re.compile(r"\bagents?\b.*\b(?:talk\w*|communicat\w*|speak\w*|discuss\w*|each other|convers\w*)\b|\b(?:talk\w*|communicat\w*|convers\w*)\b.*\bagents?\b|\bagents?\b.*\basks?\b.*\bagents?\b", re.I)  # fmt: skip
_HOW_MANY_AGENTS = re.compile(r"\b(?:first|last|order of|sequence of|next) (?:the )?agents?\b|\bagents? (?:works?|runs?|comes?|goes) (?:first|last)\b|\b(?:how many|number of|total) (?:\w+ )?agents\b(?!.*\b(?:found|find|flag\w*|object\w*|fail\w*))", re.I)  # fmt: skip
_AN_APPROVAL = re.compile(r"\b(?:after|once|when|if|press\w*|click\w*)\b.*\bapprov\w*|\bapprov\w*\b.*\b(?:after|then)\b", re.I)  # fmt: skip
_AFTERWARDS = re.compile(r"\bwhat (?:will )?(?:happens?|comes?|next)\b|\bhappens\b|\bmoney\b.*\b(?:sent|paid|released|transferred|goes|go)\b", re.I)  # fmt: skip
_ALIKE = re.compile(r"\b(?:same|duplicate\w*|shar(?:e|es|ed|ing)|common|repeat\w*|again|twice|already used|re-?us\w*|used in (?:another|other|two|2))\b", re.I)  # fmt: skip
_TWO = re.compile(r"\b(?:two|2|both|another|other|different|multiple|many|more than one|twice|again|cases|loans|companies|customers|applicants|borrowers)\b", re.I)  # fmt: skip
_MARK = re.compile(r"\b(?:pan|phone|mobile|aadhaa?r|gstin|address|account|bank statements?|statements?|e-?mail|papers?|documents?|id|owner)\b", re.I)  # fmt: skip
_NOTICES = re.compile(r"\b(?:system|app|agents?|tell|told|warn\w*|alert\w*|catch\w*|caught|detect\w*|notice\w*|find|found|know|knows|flag\w*|check\w*|compar\w*|identif\w*|see|spot\w*|possible|happen\w*|happens|if|can)\b", re.I)  # fmt: skip


FIXED: Final = frozenset(
    {
        HARD_AND_SOFT,
        WHY_A_PERSON,
        EACH_AGENT,
        EIGHT_AGENTS,
        AGENTS_TALK,
        AFTER_APPROVAL,
        BETWEEN_CASES,
    }
)
"""Whole answers: they were chosen by what was asked, and don't repeat its words."""


def explained(question: str) -> tuple[str, str] | None:
    """(answer, where to read more) for a question about how the system works. None when it is not one."""
    if _MARK.search(question) and _ALIKE.search(question) and _TWO.search(question) and _NOTICES.search(question):  # fmt: skip
        return BETWEEN_CASES, "/cases"
    if _TWO_KINDS.search(question) or _OVERRIDE.search(question):
        return HARD_AND_SOFT, "/engine"
    if _WHY_NOT.search(question):
        return WHY_A_PERSON, "/engine"
    if _TALK.search(question):
        return AGENTS_TALK, "/engine"
    if _HOW_MANY_AGENTS.search(question):
        return EIGHT_AGENTS, "/engine"
    if _AN_APPROVAL.search(question) and _AFTERWARDS.search(question):
        return AFTER_APPROVAL, "/engine"
    if _AGENT_WORK.search(question) and not _ONE_AGENT.search(question):
        return EACH_AGENT, "/engine"
    return None


_HOW_LONG = re.compile(r"\b(?:how long|(?:how much|what|kitna|enta) time|how many (?:minutes|seconds|hours)|how (?:fast|quick\w*|soon)|time (?:taken|needed|required|lag\w*)|when (?:will|do|does|can)?\b.*\b(?:results?|report|ready|finish\w*|complete\w*|come|done|over))\b", re.I)  # fmt: skip
_OF_THE_RUN = re.compile(r"\b(?:analys\w*|check(?:s|ing)?|agents?|results?|process\w*|upload\w*|submit\w*|system|run(?:s|ning)?|report|finish\w*|complete\w*|papers?|documents?|files?|pdfs?|statement|memo|grade)\b", re.I)  # fmt: skip
_OTHER_TIME = re.compile(r"\b(?:repay\w*|tenure|emi|loan (?:can|be|period|run)|loan for|business (?:be|is|age)|old|cover|months? (?:of|statement)|circle|came? back|come back|days did)\b", re.I)  # fmt: skip


def asks_how_long(question: str) -> bool:
    return bool(_HOW_LONG.search(question) and _OF_THE_RUN.search(question)) and not _OTHER_TIME.search(question)  # fmt: skip


def how_long(run_ms: Sequence[int]) -> str:
    """How long an analysis takes, from the runs that are stored."""
    seconds = sorted(max(1, round(ms / 1000)) for ms in run_ms if ms > 0)
    if not seconds:
        took = "No finished analysis with a measured time is stored yet; usually it takes about a minute."
    elif len(seconds) == 1 or seconds[0] == seconds[-1]:
        took = f"The analyses stored here took {seconds[-1]} seconds."
    else:
        took = f"The {len(seconds)} analyses stored here took between {seconds[0]} and {seconds[-1]} seconds."
    return f"{took} It starts when all documents are in and you press Start analysis, and it depends on the computer: a slow one needs longer. Then a person decides, in their own time."


# -- who decided what, and which papers are missing ---------------------------------------------------------------------------

INDIA: Final = timezone(timedelta(hours=5, minutes=30))
_WHO_WHEN = re.compile(r"\b(?:who|whom|when|(?:which|what) (?:date|day)|dates?)\b", re.I)
_PAST_DECISION = re.compile(r"\b(?:approved|rejected|declined|sent back|decided|decisions?(?: (?:was|were|taken|made))?)\b", re.I)  # fmt: skip
_NOT_PAST = re.compile(r"\bcan (?:i|we|be)\b|\b(?:i|we) can\b|\bwho (?:can|will|should|may|must|takes?|makes?|decides?|has to)\b|\bfinal decision\b|\b(?:waiting|pending|ready|open|need\w*)\b|\b(?:how|why)\b.*\bdecided?\b", re.I)  # fmt: skip


def _period(question: str, today: date) -> tuple[date, date, str] | None:
    """(first day, last day, its words) of a time that is over or still runs."""
    m = re.search(r"\b(today|yesterday|(?:last|previous|past|this) (?:week|month|year))\b", question, re.I)  # fmt: skip
    if m is None:
        return None
    word = re.sub(r"^(?:previous|past)", "last", re.sub(r"\s+", " ", m[1].lower()))
    monday, first = today - timedelta(days=today.weekday()), today.replace(day=1)
    if word == "today":
        return today, today, word
    if word == "yesterday":
        return today - timedelta(days=1), today - timedelta(days=1), word
    if word == "this week":
        return monday, today, word
    if word == "last week":
        return monday - timedelta(days=7), monday - timedelta(days=1), word
    if word == "this month":
        return first, today, word
    if word == "last month":
        end = first - timedelta(days=1)
        return end.replace(day=1), end, word
    if word == "this year":
        return today.replace(month=1, day=1), today, word
    return date(today.year - 1, 1, 1), date(today.year - 1, 12, 31), word


@dataclass(frozen=True, slots=True)
class Decided:
    case_id: str
    name: str
    status: str
    by: str
    at: datetime | None
    reason: str


_DONE: Final[Mapping[str, str]] = {"APPROVED": "approved", "REJECTED": "rejected", "SENT_BACK": "sent back"}  # fmt: skip


def decided_line(d: Decided) -> str:
    text = f"{d.name}: {_DONE[d.status]}"
    if d.by:
        text += f" by {d.by}"
    if d.at is not None:
        day = d.at.astimezone(INDIA).date()
        text += f" on {day.day} {day:%B %Y}"
    return text + "." + (f' The officer wrote: "{d.reason}"' if d.reason else "")


def who_decided(question: str, cases: Sequence[Decided], today: date) -> tuple[str, str, tuple[tuple[str, str], ...]] | None:  # fmt: skip
    """Who approved or rejected which case, and when; also "last month". None when the question is not that."""
    if not _PAST_DECISION.search(question) or _NOT_PAST.search(question):
        return None
    period = _period(question, today)
    if period is None and not _WHO_WHEN.search(question):
        return None
    low = question.lower()
    kinds = [s for s, w in (("APPROVED", r"\bapproved\b"), ("REJECTED", r"\b(?:rejected|declined)\b"), ("SENT_BACK", r"\bsent back\b")) if re.search(w, low)]  # fmt: skip
    found = [d for d in cases if d.status in (kinds or _DONE)]
    when = ""
    if period is not None:
        found = [d for d in found if d.at is not None and period[0] <= d.at.astimezone(INDIA).date() <= period[1]]  # fmt: skip
        when = f" {period[2]}"
    what = " or ".join(_DONE[k] for k in kinds) or "decided"
    head = f"{'1 case' if len(found) == 1 else f'{len(found)} cases'} {what}{when}:"
    return head, f"No case was {what}{when}.", tuple((decided_line(d), d.case_id) for d in found)


_PAPER = r"(?:documents?|papers?|files?|pdfs?)"
_MISSES = r"(?:missing|forg[eo]t\w*|without|incomplete|lack\w*|not (?:given|uploaded|submitted|there|attached|sent)|(?:no|not) (?:upload|submit)\w*|left out|skipp?\w*|short)"  # fmt: skip
_NO_PAPERS = re.compile(rf"\b{_MISSES}\b.*\b{_PAPER}\b|\b{_PAPER}\b.*\b{_MISSES}\b", re.I)
_USUALLY = re.compile(r"\b(?:most(?:ly)?|highest|often|common\w*|usual\w*|frequent\w*|generally|many times|again and again|always|every time)\b", re.I)  # fmt: skip


def missing_papers(question: str, cases: Sequence[tuple[str, str, Sequence[str]]]) -> tuple[str, str, tuple[tuple[str, str], ...]] | None:  # fmt: skip
    """`cases`: (case id, name, kinds that are missing) of every case that still waits for papers. A count of the
    kinds for "which documents are missing most often", else the cases with what each one misses."""
    if not _NO_PAPERS.search(question):
        return None
    waits = [(i, n, [d for d in MANDATORY if d in m]) for i, n, m in cases if m]
    if _USUALLY.search(question):
        tally = Counter(d for _, _, m in waits for d in m)
        lines = tuple((f"{DOCS[d][:1].upper() + DOCS[d][1:]}: missing in {'1 case' if n == 1 else f'{n} cases'}.", "") for d, n in tally.most_common())  # fmt: skip
        return f"Missing documents over {'1 case' if len(waits) == 1 else f'{len(waits)} cases'}, the most frequent first:", "No document is missing in any case today.", lines  # fmt: skip
    if not _MANY.search(question):
        return None
    lines = tuple((f"{n}: {', '.join(DOCS[d] for d in m)} missing.", i) for i, n, m in waits)
    return f"{'1 case' if len(waits) == 1 else f'{len(waits)} cases'} still without all documents:", "No case waits for documents.", lines  # fmt: skip


# -- the other companies of one case --------------------------------------------------------------------------------------------

_RELATED = re.compile(r"\b(?:relat(?:ed|ion|ions|ionship|ive|ives)|sister (?:company|companies|concerns?)|(?:same|common) (?:owners?|family|group|management|people)|owners? (?:is |are )?same|own(?:s|ed)|who (?:is|are) the owners?|connect(?:ed|ion)|link(?:ed|s)?|group compan(?:y|ies))\b", re.I)  # fmt: skip
_OF_A_PAPER = re.compile(
    r"\b(?:papers?|documents?|gst\w*|pan|udyam|kyc|statements?|balance)\b", re.I
)
_ONE_OR_MANY = re.compile(
    r"\b(?:one|same|single) (?:part(?:y|ies)|person|company|buyers?|customers?|payers?|firm|man|people)\b.*\b(?:or|diff\w*|few|two|several|many|names?|spell\w*|written)\b"
    r"|\b(?:similar|almost (?:the )?same|nearly (?:the )?same|different|two|2|duplicate) (?:\w+ )?names?\b|\bspell\w*|\bnames?\b.*\b(?:twice|two times|2 times|alike|similar|same)\b"
    r"|\bduplicate (?:part(?:y|ies)|payers?|customers?|buyers?)\b",
    re.I,
)
_CIRCLE_NOT_CHECKED: Final = {
    "MULTIHOP_NOT_ASSESSABLE": "because the case has the bank statements of one account holder only",
    "CYCLE_SEARCH_TRUNCATED": "because the search stopped at its limit",
}
"""The Fraud agent's findings that say why no search for money circles ran to its end."""
ASK_THE_OWNER: Final = (
    "The papers do not say who owns these companies, so the officer has to ask the owner."
)


def _title(name: str) -> str:
    return name.title() if name.isupper() else name


def _names(items: Sequence[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def names_it(name: str, question: str) -> bool:
    flat = f" {re.sub(r'[^a-z0-9]+', ' ', question.lower())} "
    clean = re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()
    first = clean.partition(" ")[0]
    return bool(clean) and (f" {clean} " in flat or (len(first) > 4 and f" {first} " in flat))


def related(
    question: str, applicant: str, findings: Sequence[Mapping[str, Any]], statements: Sequence[BankStatement]
) -> tuple[tuple[str, tuple[str, ...]], ...] | None:  # fmt: skip
    """What is stored about the applicant and another company: a money circle, and the payments. Never who owns whom."""
    if not _RELATED.search(question) or _OF_A_PAPER.search(question):
        return None
    circles = [f for f in findings if f.get("money_circle")]
    inside = {p["label"]: f for f in circles for p in f["money_circle"]["parties"] if not p.get("is_applicant")}  # fmt: skip
    rows = [t for s in statements if s.holder_role == "APPLICANT" for t in s.transactions if t.counterparty_raw]  # fmt: skip
    paid = {t.counterparty_raw or "" for t in rows}
    asked = [n for n in inside if names_it(n, question)]
    others = sorted({_title(n) for n in paid if names_it(n, question)} - {_title(n) for n in asked})  # fmt: skip
    if not asked and not others:
        asked = list(inside)
    unchecked = next((why for code, why in _CIRCLE_NOT_CHECKED.items() if any(f.get("code") == code for f in findings)), None)  # fmt: skip
    if not asked and not others:
        none = "No money circle was found in this case." if unchecked is None else f"We could not check for money circles in this case, {unchecked}."  # fmt: skip
        return ((f"{none} {ASK_THE_OWNER}", ()),)
    out: list[tuple[str, tuple[str, ...]]] = []
    if asked:
        f = inside[asked[0]]
        c = f["money_circle"]
        path = " to ".join(_title(p["label"]) for p in c["parties"])
        names = _names([_title(n) for n in asked])
        out.append((f"{names} {'is' if len(asked) == 1 else 'are'} in the same money circle as {applicant}: {money(c['amount_paise'])} went from {path}, and back to {applicant} in {c['elapsed_days']} days.", tuple(f["ev_ids"])))  # fmt: skip
    for name in [*[_title(n) for n in asked], *others][:4]:
        mine = [t for t in rows if _title(t.counterparty_raw or "") == name]
        if not mine:
            continue
        came, went = (sum(t.amount_paise for t in mine if t.direction == d) for d in ("CR", "DR"))
        sums = " and ".join(x for x in (f"{money(came)} came in" if came else "", f"{money(went)} went out" if went else "") if x)  # fmt: skip
        none = " No money circle was found with this company." if unchecked is None else f" We could not check for a money circle with this company, {unchecked}."  # fmt: skip
        circle = "" if any(_title(n) == name for n in asked) else none
        out.append((f"{len(mine)} payment{'' if len(mine) == 1 else 's'} with {name} in the bank statement: {sums}.{circle}", tuple(t.ev_id for t in mine[:20])))  # fmt: skip
    out.append((ASK_THE_OWNER, ()))
    return tuple(out)


def same_party(
    question: str, findings: Sequence[Mapping[str, Any]], results: Sequence[Mapping[str, Any]], statements: Sequence[BankStatement]
) -> tuple[tuple[str, tuple[str, ...]], ...] | None:  # fmt: skip
    """Is a payer one party, or a few with almost the same name: the share, the limit, and the names the Fraud agent
    noted. Those names are not joined, so the real share can be larger."""
    if not _ONE_OR_MANY.search(question):
        return None
    out: list[tuple[str, tuple[str, ...]]] = []
    r = next((r for r in results if r["rule_id"] == "POL-CON-001"), None)
    if r is not None and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", r["observed_text"]):
        found, needed = rule_values("POL-CON-001", r["observed_text"], r["threshold_text"])
        out.append((f"The largest single payer gives {found} of the money; the policy needs {needed}.", tuple(r["ev_ids"])))  # fmt: skip
    printed = {t.ev_id: _title(t.counterparty_raw or "") for s in statements for t in s.transactions}  # fmt: skip
    groups: list[set[str]] = []
    ev: list[str] = []
    for f in findings:
        names = {printed.get(e, "") for e in f["ev_ids"]} - {""} if f["code"] == "POSSIBLE_SAME_PARTY" else set()  # fmt: skip
        if len(names) < 2:
            continue
        ev += f["ev_ids"]
        near = [g for g in groups if g & names]
        groups = [g for g in groups if not g & names] + [names.union(*near)]
    spelled = sorted({n for n in printed.values() if n and names_it(n, question)})
    if len(spelled) > 1:
        ids = tuple(e for e, n in printed.items() if n in spelled)[:20]
        out.append((f"The bank statement prints that name in {len(spelled)} ways: {_names(spelled)}. They may be one party; only the owner can say.", ids))  # fmt: skip
    if groups:
        lists = "; ".join(_names(sorted(g)) for g in groups)
        out.append((f"The Fraud agent noted names that may be the same party: {lists}. They are counted separately, so ask the owner whether they are one.", tuple(dict.fromkeys(ev))[:20]))  # fmt: skip
    else:
        out.append(("The Fraud agent noted no payer names that may be the same party.", ()))
    return tuple(out)


def about_companies(question: str) -> bool:
    """About the other companies of one case: who is related to whom, and one payer with two names."""
    return _ONE_OR_MANY.search(question) is not None or (
        _RELATED.search(question) is not None and not _OF_A_PAPER.search(question)
    )


def about_a_figure(question: str) -> bool:
    """Asked on the page of a case, "is the cover safe" is about that case and not about the policy in general."""
    return _measured(question) is not None and HOW_CLOSE.search(question) is not None


_BEST_OF = re.compile(r"\b(?:largest|biggest|highest|lowest|smallest|best|worst|safest|most|least|maximum|minimum|top)\s+((?:[a-z]+\s*){1,4})", re.I)  # fmt: skip
_OF_WHAT = frozenset(
    re.findall(
        r"\S+",
        "case cases company companies firm firms business businesses loan loans amount amounts money request requests"
        " applicant applicants borrower borrowers application applications file files customer customers buyer buyers"
        " payer payers party parties client clients supplier suppliers payment payments deposit deposits transaction"
        " transactions credit credits debit debits withdrawal withdrawals sale sales income turnover month months risk"
        " risky grade grades rating score scores points marks cover coverage dscr cibil gap gaps difference share cash"
        " bounce bounces bounced cheque cheques cheque balance rate interest emi tenure limit rule asked ask asks asking"
        " wants want wanted paid pay pays gave gives suspicious serious dangerous recent one ones missing often common"
        " commonly frequently usually uploaded submitted forgotten frequent age vintage finding findings objection objections papers paper document documents bank gst years old"
        " number numbers value fraud cheat circle inflow outflow need needs loaned lend lending allowed possible credit",
    )
)


def top_of_nothing_here(question: str) -> bool:
    """ "The largest warehouse", "the best cook": the word that makes it a ranking fits, the thing that is ranked
    is nothing this app holds."""
    found = _BEST_OF.search(question)
    if found is None:
        return False
    rest = [w for w in found[1].lower().split() if len(w) > 3 and w not in _SMALL]
    return bool(rest) and not any(w in _OF_WHAT for w in rest)


_SMALL = frozenset(re.findall(r"\S+", "needed required that this these those much many with from have which what whom whose there here case first list show among them they their than then over all wale wala will would should could does been were into"))  # fmt: skip
