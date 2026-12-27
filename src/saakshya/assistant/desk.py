"""The helper on every page: questions about all cases, about the lending rules, and about using the app.

Three sources and nothing else: the stored results of the cases, the policy and score files the agents use, and a
short list of how-to answers. Lists and counts are worked out here. Rules and how-to answers are found by the same
search as the case questions. A local model, when there is one, may only word the facts that were found."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_DOWN, Decimal
from difflib import get_close_matches
from typing import Any, Final

from saakshya.agents.cam_writer.words import RULES, rule_values
from saakshya.agents.cash_flow.agent import CashFlowConfig
from saakshya.assistant import guide, subjects
from saakshya.assistant.answer import (
    FUTURE,
    MAX_QUESTION,
    MIN_COVER,
    OFFER_DESK,
    ORDER,
    SECRET,
    Answer,
    Writer,
    check,
)
from saakshya.assistant.cards import DOCS, FACTORS, MANDATORY, Card, money
from saakshya.assistant.search import normalised, rank, words
from saakshya.assistant.tools import _amount as amount_in

GRADES: Final = "ABCDE"
SHOWN: Final = 10
"""Cases in one answer; the page with all cases has the rest."""


@dataclass(frozen=True, slots=True)
class CaseRow:
    case_id: str
    name: str
    status: str
    amount_paise: int | None = None
    blocked: bool = False
    grade: str | None = None
    points: int | None = None
    findings: tuple[str, ...] = ()
    """Codes of all findings from medium up, without the ones of the policy agent."""
    serious: bool = False
    """One of them is high or critical."""
    to_answer: bool = False
    """An objection is open: the officer has to answer it before approving."""
    cover: str | None = None
    """Cover after the loan, as stored."""
    bounces: int = 0
    reason: str = ""
    """What the officer wrote with the last decision."""
    decided_by: str = ""
    decided_at: datetime | None = None
    figures: Mapping[str, str] = field(default_factory=dict)
    """Rule id -> the figure that was held against the rule, as stored."""
    failed: Collection[str] = ()
    """Rule ids that did not pass."""
    missing: tuple[str, ...] = ()
    """Kinds of mandatory documents this case still waits for."""
    gst_gap: tuple[int, str] = (0, "")
    """How far bank and GST are apart, in basis points and in the words of the finding."""
    circle: tuple[str, ...] = ()
    """The other companies of a money circle."""
    run_ms: int = 0
    """How long the last analysis took."""


@dataclass(frozen=True, slots=True)
class DeskLine:
    text: str
    link: str | None = None


@dataclass(frozen=True, slots=True)
class DeskAnswer:
    lines: tuple[DeskLine, ...]
    how: str
    """CASES (stored results), POLICY, HELP, CASE (one case), MODEL, NOT_FOUND or REFUSED."""
    case_id: str | None = None
    dropped: int = 0
    sure: bool = False
    """Our own help, matched as a whole: it need not repeat the words of the question."""


HELP: Final[tuple[tuple[str, str, str], ...]] = (
    (
        "To start a new loan case, open Cases and choose New case. Give the business name, then add its documents.",
        "/cases/new",
        "new create add start open loan application begin how",
    ),
    (
        "To upload documents, open the case and choose Upload documents. Seven kinds are read: bank statement, GST return, financial statements, KYC, Udyam, credit report and loan application.",
        "/cases",
        "upload add file pdf paper document where how",
    ),
    (
        "After the documents are in, press Start analysis on the case. The eight agents then work by themselves, usually for less than a minute.",
        "/cases",
        "run analysis begin agent start how",
    ),
    (
        "Only a person decides. An officer or an admin can approve, reject or send back a case on its page. No agent and no model can do that.",
        "/desk",
        "who can approve decide permission officer human decision sanction final whose",
    ),
    (
        "No money is ever paid out by this system. An approval only writes a draft sanction record in a practice ledger.",
        "/engine",
        "disburse money transfer pay out release automatic ledger",
    ),
    (
        "To see how a result was made, open the case and choose See what each agent did. Every step shows its idea and its real code.",
        "/cases",
        "explain agent step code show how result made work",
    ),
    (
        "Every decision is written to the audit trail. The newest line is first. Each line is locked to the line before it, so a changed line is found.",
        "/audit",
        "audit trail history log who did record hash chain tamper",
    ),
    (
        "On Try to fool us you pick a trick, or use your own PDFs, and see whether the agents catch it.",
        "/try",
        "fool trick test cheat fraud try demo own",
    ),
    (
        "How it works shows all eight agents, every rule and the full score card.",
        "/engine",
        "how works agent rule score card architecture system",
    ),
    (
        "The eight agents are Intake, Cash flow, Fraud, Credit risk, Policy, Structuring, Challenger and Memo.",
        "/engine",
        "agents agent list name eight many which who names team",
    ),
    (
        "All data here is made up for the demo. No real customer or bank is in it.",
        "/engine",
        "real data synthetic made up customer true fake",
    ),
    (
        "Agents use fixed checks and sums. A small model on this computer may word an answer when it is switched on; it never decides, and its numbers are checked.",
        "/engine",
        "ai model llm ollama gpt rag intelligence machine learning",
    ),
    (
        "To delete a case that has no decision yet, open it and choose Delete case. The audit trail keeps a record.",
        "/cases",
        "delete remove clear case",
    ),
    (
        "The switch at the top right changes between the light and the dark screen.",
        "/desk",
        "dark light theme colour mode screen",
    ),
)
"""(answer, where to go, other words people use)"""

WORDS: Final[tuple[tuple[str, str], ...]] = (
    (
        subjects.HARD_AND_SOFT,
        "difference hard soft rule fail approve meaning",
    ),
    (
        "An objection is the Challenger's reason against the loan. The officer has to answer it before approving. A hard objection can't be answered away: nobody can approve, only reject or send back.",
        "objection hard challenger meaning answer",
    ),
    (
        "Circular trading: money goes from one company through others and comes back to the first, so the sales look bigger than they are.",
        "circular trading circle money round meaning",
    ),
    (
        "The proposed loan is the smallest of three amounts: what was asked for, the policy's maximum, and what the yearly free cash can carry at the lowest allowed cover.",
        "how decide calculated limit amount smallest size proposed",
    ),
    (
        "The EMI is the same payment every month. It is worked out from the loan amount, the interest rate and the number of months.",
        "emi formula how worked calculated instalment meaning",
    ),
)
"""(what a word of the app means, other words people use). Without a number: numbers come from the policy."""

RULE_KEYS: Final[Mapping[str, str]] = {
    "POL-AMT-001": "maximum largest biggest loan amount limit cap crore how much",
    "POL-TEN-001": "maximum tenure years months long period repay time",
    "POL-DSCR-001": "dscr cover cash repay debt service emi minimum bank requirement",
    "POL-BNC-001": "bounce cheque returned mandate how many",
    "POL-KYC-001": "kyc pan name identity mismatch",
    "POL-UDY-001": "udyam msme registration registered certificate",
    "POL-SEC-001": "sector industry business company firm shop type banned excluded not allowed lend give crypto gambling arms",
    "POL-RSK-001": "risk grade missing",
    "POL-FRD-001": "fraud circular circle critical money flag",
    "POL-VIN-001": "vintage age old years business minimum new startup",
    "POL-BUR-001": "cibil credit score bureau minimum",
    "POL-BUR-002": "bureau report age old stale recent days",
    "POL-REC-001": "gst bank mismatch gap sales match",
    "POL-CSH-001": "cash deposit share maximum",
    "POL-CON-001": "customer payer concentration single buyer depend maximum",
}


def policy_cards(engine: Mapping[str, Any]) -> tuple[Card, ...]:
    """Every rule, rate and grade line of the loaded policy and score card, one fact each."""
    texts: list[tuple[str, str]] = []
    for r in engine["rules"]:
        code = r["rule_id"]
        name = RULES.get(code, (code, ""))[0]
        limit = r["threshold_text"]
        if limit.startswith("NOT_IN"):
            kinds = limit.partition("[")[2].rstrip("]").lower().replace("_", " ")
            needs = f"no loan for {kinds}"
        else:
            needs = f"needed: {'none' if limit == 'EQ 0' else rule_values(code, '', limit)[1]}"
        kind = (
            "Hard rule: if it does not pass, nobody can approve."
            if r["rule_kind"] == "HARD"
            else "Soft rule: the officer is warned and decides."
        )
        texts.append(
            (
                f"{name} ({code}, clause {r['clause_ref'].removeprefix('POL-')}), {needs}. {kind} Why: {r['reason']}",
                RULE_KEYS.get(code, "") + " rule policy limit clause allowed",
            )
        )
    rates = ", ".join(f"{g} {bp / 100:g}%" for g, bp in engine["rate_bps_by_grade"].items())
    texts.append(
        (
            f"Interest rate a year by risk grade: {rates}.",
            "interest rate price percent charge grade",
        )
    )
    texts.append(
        (
            f"The loan can run for {', '.join(map(str, engine['tenures_months']))} months. The smallest loan is {money(engine['min_loan_paise'])}.",
            "tenure months smallest minimum loan amount choose",
        )
    )
    grades = ", ".join(f"{g['grade']} from {g['min_points']}" for g in engine["grades"])
    texts.append(
        (
            f"Risk grade by points out of 100: {grades}.",
            "grade score points how decided calculated calculate worked method risk scale",
        )
    )
    papers = ", ".join(DOCS[d] for d in MANDATORY)
    texts.append(
        (
            f"{len(MANDATORY)} documents are mandatory: {papers}. A credit bureau report is read too when it is given.",
            "documents papers files mandatory compulsory must list gst return udyam",
        )
    )
    texts.append(
        (
            f"The bank statement should cover {CashFlowConfig().required_months} months. With fewer, the figures are marked as partial.",
            "bank statement how many months period",
        )
    )
    texts += WORDS
    for cap in engine["caps"]:
        texts.append(
            (
                f"Whatever the points say, the grade can't be better than {cap['capped_at']}: {cap['reason']}",
                "grade cap held down limit fraud kyc",
            )
        )
    card = next((c for c in engine["cards"] if c["card_id"] == "standard"), None)
    for f in card["factors"] if card else []:
        label, keys = next(
            (v for k, v in FACTORS.items() if f["factor_code"].startswith(k)),
            (f["factor_code"].removesuffix("_F").lower().replace("_", " "), ""),
        )
        texts.append(
            (
                f"{label[:1].upper() + label[1:]} gives up to {f['max_points']} of 100 points in the score.",
                keys + " points weight score card",
            )
        )
    return tuple(Card(f"F{i}", "policy", t, (), k) for i, (t, k) in enumerate(texts, 1))


def help_cards(first: int) -> tuple[Card, ...]:
    return tuple(Card(f"F{i}", "help", h[0], (), h[2]) for i, h in enumerate(HELP, first))


_PAPER = r"(?:papers?|documents?|files?|pdfs?|statements?|returns?|records?|certificates?|reports?|applications?)"
_HOW = r"(?:how|where|can i|may i|i want to|help me)"
_ABOUT: Final = tuple(
    re.compile(p, re.I)
    for p in (
        rf"\b{_HOW}\b.*\b(?:new|start|create|open|add|begin|make|enter|register)\b.*\b(?:case|loan|application)\b|^(?:new|start|create|add) (?:a |an )?(?:new )?(?:case|loan|application)\b",
        rf"\bupload\w*\b|\b{_HOW}\b.*\b(?:put|add|attach|submit|load)\b.*\b{_PAPER}\b|\b(?:which|what) {_PAPER} (?:does|do|can) (?:this app|the app|it|you|the agents?|the system) (?:read|take|accept|understand|need)\b",
        r"\b(?:start|begin|run|launch)\w*\b.*\b(?:analysis|checks?|agents?)\b",
        r"\bwho(?:se)?\b(?!.*\b(?:grade|amount)\b).*\b(?:approve|reject|sanction|decide|decides|decision)\b|\b(?:can|may|how (?:do|can|to))\b(?!.*\b(?:grade|amount|if|when)\b).*\b(?:approve|reject|sanction)\b(?! letter)|\bsend\b.*\bback\b|\bwhat does (?:approve|reject|send back)\b",
        r"\bdisburs\w*|\b(?:does|do|can|will|is|are)\b.*\b(?:app|system|you|it|agents?|here)\b.*\b(?:pay|pays|paid|transfer\w*|release\w*)\b.*\b(?:money|loans?|amounts?|out)\b",
        r"\bcode\b|\bwhat (?:each|every|the) agents? did\b|\bhow\b.*\bresults?\b.*\bmade\b",
        r"\baudit\b|\bwho (?:did|changed|touched) (?:what|it|which)\b|\b(?:activity|action) (?:log|history)\b",
        r"\bfool\b|\btricks?\b|\b(?:test|try)\b.*\b(?:app|agents?|system|fake|own (?:papers?|pdfs?|files?))\b",
        r"\bhow (?:does|do) (?:it|this|the (?:app|system|agents?)|this (?:app|system))\b.*\bworks?\b|\bwhere\b.*\b(?:rules?|score ?card)\b",
        r"\b(?:names?|list|which|who|what)\b.*\bagents\b",
        r"^(?:is|are|do|does)\b.*\b(?:real|fake|true|made.?up|synthetic|dummy)\b.*|\bmade.?up data\b",
        r"^(?=.*\b(?:do|does|is|are|which|what)\b)(?=.*\b(?:you|app|this|it|here|agents?|system)\b).*\b(?:ai|llm|gpt|ollama|rag|machine learning|language model|model)\b",
        r"\b(?:delete|remove|erase)\w*\b.*\b(?:cases?|applications?|this|it)\b",
        r"\bdark\b|\bthemes?\b|\bnight mode\b|\blight (?:mode|screen)\b",
    )
)
"""What a question must be about before the help text on the same line of HELP may answer it. A word in common is not
enough: "why do banks ask for so many papers" is no question about our upload page."""
_UPLOADING: Final = re.compile(
    rf"\b(?:where|how) (?:do|can|could|should|to|must|would|may)\b.*\b(?:upload|add|attach|submit|put)\b.*\b{_PAPER}\b",
    re.I,
)
_SHARED: Final = frozenset(w for x in re.findall(r"\w+", "read statement statements name names customer customers business businesses shop shops firm company companies bank banks paper papers document documents file files good better best new old young year years month months day days money people person human buyer buyers buy sell team work working learn start open pay late early owner sales sale own show say first last many much big small large one two way make made give take keep start fail real clean clear write written open time long short need trust train market person party parts change changed other same low high why how who what when where which") for w in words(x))  # fmt: skip
"""Words that our rules share with any talk about a shop. A rule answers only when the question holds another one."""
_FIGURE = re.compile(r"\bhow old (?:must|should|can|is)\b|\bage of\b|\bhow long\b.*\bloans?\b|\bloans?\b.*\bhow long\b|\bstatements?\b.*\bmonths?\b|\bmonths?\b.*\bstatements?\b|\b(?:one|single|same) (?:customer|buyer|payer)\b|\bpercent\b|%|\bhow many (?:months|payments|years)\b", re.I)  # fmt: skip


_TOPIC: Final[tuple[tuple[str, tuple[str, ...], str], ...]] = (
    (r"circle|circular|round|rotat\w*|loop\w*|cycl\w*|back and forth", ("CIRCULAR_TRADING", "ROUND_TRIPPING"), "money going round"),
    (r"hidd?en|hid(?:e|es|ing)?\b|conceal\w*|invisible|inject\w*|white (?:text|writing|words)|unseen", ("HIDDEN_TEXT", "INJECTION_PHRASE"), "hidden text in a file"),
    (r"kyc|identity|gstin|pan\b|(?:another|other|different|wrong) (?:company|firm|business|name|paper)", ("KYC_IDENTITY_MISMATCH", "UDYAM_INVALID"), "a paper of another company"),
    (r"gst|tax|(?:fake|false|bogus|inflated|less|more) sales?", ("GST_BANK_MISMATCH",), "bank and GST not matching"),
    (r"chang|edit|alter|tamper|forge|balance|add(?:s|ing)? up|statements? (?:problems?|issues?|errors?|mistakes?|wrong)|(?:problems?|issues?|errors?|mistakes?) (?:in|with) (?:the |its |their )?(?:bank )?statements?", ("BALANCE_BREAK", "TAMPER_METADATA"), "a changed number"),
)  # fmt: skip
_CASES = re.compile(
    r"\b(cases?|loans?|business(?:es)?|compan(?:y|ies|ys)|firms?|files?|any ?(?:one|body)|some ?(?:one|body)|no ?(?:one|body)|applications?|customers?|borrowers?|which|who(?:m|se)?|desk|where|check first|look first|today|waiting|pending|my work|next|how many)\b",
    re.I,
)
TELL: Final = re.compile(
    r"\b(tell (?:me )?about|about tell|what about|status of|summary of|how is)\b", re.I
)
_ASKS = re.compile(
    r"\b(which|who(?:m|se)?|any|any ?(?:one|body)|some ?(?:one|body)|no ?(?:one|body)|where|how many|list|show|all|among|cases?|compan(?:y|ies|ys)|firms|businesses)\b",
    re.I,
)
_MEANING = re.compile(r"\b(what (?:is|are|does)|mean(?:s|ing)?|explain|define|definition)\b", re.I)
_BOUND = re.compile(r"\b(above|over|not more than|no more than|at most|more than|greater than|bigger than|at least|not less than|below|under|less than|smaller than|within|up ?to)\b\s*(.*)", re.I)  # fmt: skip
_BOUND_UP = (
    "above",
    "over",
    "more than",
    "greater than",
    "bigger than",
    "at least",
    "not less than",
)
_BOUND_INCLUDES = ("at least", "not less than", "at most", "not more than", "no more than", "within", "up to", "upto")  # fmt: skip
_GRADE = re.compile(r"\bgrade\s+([a-e])\b(?!\s+[b-e]\b)|\b([a-e])\s+grade\b", re.I)
_NUMBER = re.compile(
    r"\b[0-9][0-9,]*(?:\.[0-9]+)?\s*(?:lakhs?|lacs?|crores?|cr|thousand|k|rs|rupees)?\b", re.I
)
_RETURNED = re.compile(
    r"\b(?:bounc\w*|dishonou?r\w*)|\bbad (?:cheques?|checks?)|\b(?:cheques?|checks?) (?:history|problems?|issues?|trouble)\b|\b(?:cheques?|checks?|chq|mandates?)\b.{0,30}\b(?:return\w*|came back|unpaid|failed)\b"
    r"|\b(?:return\w*|unpaid)\b.{0,30}\b(?:cheques?|checks?|chq|mandates?)\b"
)
_SALES = re.compile(r"\b(?:sales?|turnover|revenue)\b")
_APART = re.compile(r"\b(?:not|differ\w*|mismatch\w*|match\w*|gap|same|more|less|higher|lower|bigger|smaller|inflat\w*|vs|versus|compar\w*|don'?t|doesn'?t)\b")  # fmt: skip
_TOTAL = re.compile(r"\b(?:how much|total|altogether|sum|all together|in all|combined|together)\b")
_MONEY = re.compile(
    r"\b(?:money|amount|loans?|asked?|asks?|asking|wants?|wanted|request\w*|rupees|rs)\b"
)
_NOT_A_SUM = re.compile(
    r"\b(?:average|avg|minimum|maximum|min|max|allowed|limit|largest|biggest|smallest|lowest|highest|each|per|mean)\b"
)
_STATE: Final[tuple[tuple[str, Callable[[CaseRow], bool], str], ...]] = (
    (r"\b(?:waiting|pending)\b", lambda r: r.status == "AWAITING_APPROVAL", "waiting for a decision"),
    (r"\bapproved\b", lambda r: r.status == "APPROVED", "approved"),
    (r"\b(?:rejected|declined|turned down)\b", lambda r: r.status == "REJECTED", "rejected"),
    (r"\bblocked\b", lambda r: r.blocked and r.status == "AWAITING_APPROVAL", "blocked"),
)  # fmt: skip
_WHY = re.compile(r"\b(?:why|reason|because|wajah)\b")
_WROTE = re.compile(r"\b(?:officer|reviewer|manager|he|she)\b.*\b(?:wrote|write|said|noted|comments?|remarks?)\b|\b(?:comments?|remarks?)\b")  # fmt: skip
_DECIDED = re.compile(
    r"\b(?:reject\w*|refus\w*|declin\w*|turned down|approv\w*|sent back|decision|decided)\b"
)
_RULE = re.compile(
    r"\b(policy|rules?|clauses?|limits?|allowed?|minimum|maximum|interest|rates?)\b", re.I
)
_HOW_TO = re.compile(r"\b(how (?:do|can|to|does)|where|can i|who can|what is this|help)\b", re.I)


def _link(row: CaseRow) -> str:
    return f"/cases/{row.case_id}"


def _about(row: CaseRow) -> str:
    parts = [money(row.amount_paise)] if row.amount_paise else []
    if row.grade:
        parts.append(f"grade {row.grade}")
    state = {
        "AWAITING_APPROVAL": "blocked"
        if row.blocked
        else "an objection needs an answer first"
        if row.to_answer
        else "ready for a decision",
        "NEEDS_DOCS": "waiting for documents",
    }
    parts.append(state.get(row.status, row.status.replace("_", " ").lower()))
    return f"{row.name}: {', '.join(parts)}."


def _risk(row: CaseRow) -> tuple[int, int, int, int]:
    grade = GRADES.index(row.grade) if row.grade and row.grade in GRADES else -1
    return (int(row.blocked), grade, int(row.to_answer), -(row.points or 0))


def _why(row: CaseRow) -> str:
    return f'{_about(row)} The officer wrote: "{row.reason}"' if row.reason else _about(row)


def _covered(row: CaseRow) -> str:
    return f"{row.name}: cover after the loan {_cut(row.cover)}." if row.cover else _about(row)


def _cut(value: str | None) -> str:
    return format(Decimal(value or "0").quantize(Decimal("0.01"), rounding=ROUND_DOWN), "f")


def _listed(
    head: str, rows: Sequence[CaseRow], none: str, say: Callable[[CaseRow], str] = _about
) -> tuple[DeskLine, ...]:
    if not rows:
        return (DeskLine(none),)
    more = [DeskLine(f"And {len(rows) - SHOWN} more.", "/cases")] if len(rows) > SHOWN else []
    return (DeskLine(head), *(DeskLine(say(r), _link(r)) for r in rows[:SHOWN]), *more)


def _count(n: int, one: str) -> str:
    return f"{n} {one}" if n == 1 else f"{n} {one}s"


def about_cases(text: str, rows: Sequence[CaseRow]) -> tuple[DeskLine, ...] | None:
    """Lists and counts over all cases. None when the question is not one of these. An amount or a grade in the
    question narrows the cases first; the rest of the question then works on what is left."""
    low = text.lower()
    if not _CASES.search(low) or re.search(r"\bwhich agents?\b|\baudit\b", low):
        return None
    asks = bool(_ASKS.search(low))
    head: list[str] = []
    if (bound := _BOUND.search(low)) and (limit := amount_in(bound[2])) and limit >= 1000_00:
        word = re.sub(r"\s+", " ", bound[1].lower())
        more, equal = word in _BOUND_UP, word in _BOUND_INCLUDES or word == "up to"
        rows = [
            r
            for r in rows
            if r.amount_paise
            and (
                (r.amount_paise >= limit if equal else r.amount_paise > limit)
                if more
                else (r.amount_paise <= limit if equal else r.amount_paise < limit)
            )
        ]
        sign = ("at least" if equal else "above") if more else ("at most" if equal else "below")
        head.append(f"{sign} {money(limit)}")
    if asks and not _MEANING.search(low) and (g := _GRADE.search(low)):
        rows = [r for r in rows if r.grade == (g[1] or g[2]).upper()]
        head.append(f"with grade {(g[1] or g[2]).upper()}")
    counting = re.search(r"\bhow many\b", low) and not re.search(r"\b(?:money|amount|rupees|asked?|asks?|wants?|wanted)\b", low)  # fmt: skip
    if _TOTAL.search(low) and _MONEY.search(low) and not counting and not _MEANING.search(low) and not _NOT_A_SUM.search(low):  # fmt: skip
        for pattern, keep, label in _STATE:
            if re.search(pattern, low):
                rows = [r for r in rows if keep(r)]
                head.append(label)
        total = sum(r.amount_paise or 0 for r in rows)
        if head:
            return _listed(f"{_count(len(rows), 'case')} {' '.join(head)} ask for {money(total)} in all:", rows, f"No case {' '.join(head)}.")  # fmt: skip
        if re.search(r"\b(?:asked?|asks?|asking|wants?|wanted|request\w*|amount)\b", low):
            return (DeskLine(f"All cases together ask for {money(total)}.", "/desk"),)
    if (done := _over(low, rows, asks)) is not None:
        return done
    if head:
        return _listed(
            f"{_count(len(rows), 'case')} {' '.join(head)}:", rows, f"No case {' '.join(head)}."
        )
    return None


def _over(low: str, rows: Sequence[CaseRow], asks: bool) -> tuple[DeskLine, ...] | None:
    graded = [r for r in rows if r.grade in tuple(GRADES)]
    waiting = [r for r in rows if r.status == "AWAITING_APPROVAL"]
    covers = sorted((r for r in rows if r.cover), key=lambda r: Decimal(r.cover or "0"))
    if asks and covers and re.search(r"\b(dscr|cover)\b", low) and not _RULE.search(low):
        high = re.search(r"\b(highest|best|biggest|strongest)\b", low)
        return _listed(f"Cover after the loan, the {'highest' if high else 'lowest'} first:", (covers[::-1] if high else covers)[: 3 if high or re.search(r"\b(lowest|weakest|least)\b", low) else None], "", _covered)  # fmt: skip
    if re.search(
        r"\b(risk(?:iest|y)|highest risk|most risk|(?:biggest|greatest|maximum|max|top) risk|risk (?:is )?(?:the )?(?:highest|biggest|most)|worst|most dangerous|weakest)\b",
        low,
    ):
        return _listed("Highest risk first, by hard rule, grade and points:", sorted(graded, key=_risk, reverse=True)[:3], "No case has a grade yet.")  # fmt: skip
    if re.search(r"\b(safest|lowest risk|least risk|best|strongest)\b", low):
        return _listed("Lowest risk first, by hard rule, grade and points:", sorted(graded, key=_risk)[:3], "No case has a grade yet.")  # fmt: skip
    if re.search(r"\b(largest|biggest|highest amount|most money)\b", low) or (asks and re.search(r"\b(maximum|max|most|highest|top)\b", low) and re.search(r"\b(wants?|wanted|asks?|asked|requests?|requested|borrow\w*|appl(?:y|ies|ied))\b", low) and not _MEANING.search(low)):  # fmt: skip
        return _listed("Largest loans asked for:", sorted((r for r in rows if r.amount_paise), key=lambda r: -(r.amount_paise or 0))[:3], "No case has an amount yet.")  # fmt: skip
    if asks and re.search(r"\b(smallest|lowest|least|minimum|cheapest|tiniest)\b", low) and re.search(r"\b(loans?|amount|money|requests?|asked|asks?|wants?|wanted)\b", low) and not _MEANING.search(low):  # fmt: skip
        return _listed("Smallest loans asked for:", sorted((r for r in rows if r.amount_paise), key=lambda r: r.amount_paise or 0)[:3], "No case has an amount yet.")  # fmt: skip
    if re.search(r"\b(average|avg|mean) (?:loan|amount|size|value)\b", low):
        sums = [r.amount_paise for r in rows if r.amount_paise]
        return (DeskLine(f"On average {_count(len(sums), 'case')} asked for {money(sum(sums) // len(sums))}." if sums else "No case has an amount yet.", "/desk"),)  # fmt: skip
    if re.search(
        r"\b(newest|latest|last|most recent) (?:one|case|file|application|loan|company)\b", low
    ):
        return _listed("The newest case:", rows[:1], "There is no case yet.")
    if re.search(r"\b(oldest|earliest|first) (?:one|case|file|application|loan|company)\b|\b(?:came|is|was) (?:first|oldest)\b", low):  # fmt: skip
        return _listed("The oldest case:", rows[-1:], "There is no case yet.")
    if re.search(
        r"\b(?:which|list|show|how many|any)\b.*\b(?:(?:i|we) can|can (?:i|we|be))\b.*\bapproved?\b",
        low,
    ):
        found = [r for r in waiting if not (r.blocked or r.to_answer)]
        return _listed(f"{_count(len(found), 'case')} that can be approved now, with no open objection:", found, "No waiting case can be approved as it is.")  # fmt: skip
    if re.search(r"\b(approved)\b", low):
        found = [r for r in rows if r.status == "APPROVED"]
        return _listed(f"{_count(len(found), 'case')} approved:", found, "No case is approved yet.")
    if re.search(r"\b(rejected|refused|declined)\b", low):
        found = [r for r in rows if r.status == "REJECTED"]
        return _listed(
            f"{_count(len(found), 'case')} rejected:", found, "No case is rejected yet.", _why
        )
    if re.search(r"\b(blocked|stopped|(?:can ?not|can'?t|cant) (?:be )?approved?)\b", low):
        found = [r for r in waiting if r.blocked]
        return _listed(f"{_count(len(found), 'case')} blocked:", found, "No waiting case is blocked.")  # fmt: skip
    if asks and "objection" in low and not _MEANING.search(low):
        found = [r for r in waiting if r.to_answer]
        return _listed(f"{_count(len(found), 'case')} with an open objection:", found, "No waiting case has an open objection.")  # fmt: skip
    if asks and re.search(r"\b(clean|honest|genuine|(?:no|without(?: any)?) (?:problems?|issues?|fraud|findings?|objections?))\b", low):  # fmt: skip
        found = [r for r in waiting if r.grade and not (r.blocked or r.serious or r.to_answer)]
        return _listed(f"{_count(len(found), 'case')} waiting with nothing serious and no open objection:", found, "Every waiting case has something to look at.")  # fmt: skip
    if asks and _RETURNED.search(low) and not re.search(r"\b(allowed|limit|more than|maximum|rule)\b", low):  # fmt: skip
        found = [r for r in rows if r.bounces]
        return _listed(f"{_count(len(found), 'case')} with returned cheques:", found, "No case has a returned cheque.", lambda r: f"{r.name}: {_count(r.bounces, 'returned cheque')} in the review period.")  # fmt: skip
    if re.search(r"\b(missing|need(?:s|ing)?) (?:a |the |any |more )?(documents?|papers?|files?|statements?)\b", low):  # fmt: skip
        found = [r for r in rows if r.status in ("NEEDS_DOCS", "DRAFT", "UPLOADED")]
        return _listed(f"{_count(len(found), 'case')} still without all documents:", found, "No case waits for documents.")  # fmt: skip
    if asks and _SALES.search(low) and re.search(r"\bbank\b", low) and _APART.search(low) and not _MEANING.search(low):  # fmt: skip
        found = [r for r in rows if "GST_BANK_MISMATCH" in r.findings]
        return _listed(f"{_count(len(found), 'case')} with bank and GST not matching:", found, "No case has bank and GST not matching.")  # fmt: skip
    for pattern, codes, name in _TOPIC:
        if re.search(rf"\b(?:{pattern})", low) and asks:
            found = [r for r in rows if set(codes) & set(r.findings)]
            return _listed(f"{_count(len(found), 'case')} with {name}:", found, f"No case has {name}.")  # fmt: skip
    if re.search(
        r"\b(fraud|suspicious|flagged|cheat|fake|(?:high|critical|serious) (?:severity|finding|risk))",
        low,
    ):
        found = [r for r in rows if r.serious]
        return _listed(f"{_count(len(found), 'case')} with a serious finding:", found, "No case has a serious finding.")  # fmt: skip
    if re.search(r"\b(waiting|pending|my work|what (?:should|do) i do|(?:do|check|look|see|open|start|take|review|handle|work|begin|tackle|attend)(?: at| on| to)? first|(?:do|check|look|see|open|start|take|review|handle|work)(?: at| on)? (?:\w+ )?next|next (?:case|one|file|company|application|loan)|what(?: is|\'s|(?: comes)?) next|to do|to decide|need(?:s)? me|need(?:s)? (?:\w+ )?(?:attention|decision|review|action))\b", low):  # fmt: skip
        clear = sorted(waiting, key=_risk)
        return _listed(f"{_count(len(waiting), 'case')} waiting for a decision, the clearest first:", clear, "Nothing waits for a decision.")  # fmt: skip
    if re.search(r"\b(total|altogether|sum)\b", low) and re.search(r"\b(money|amount|asked|value|loans?)\b", low) and not re.search(r"\bhow many\b", low):  # fmt: skip
        asked = sum(r.amount_paise or 0 for r in rows)
        return (DeskLine(f"All cases together ask for {money(asked)}.", "/desk"),)
    if re.search(
        r"\b(how many|number of|count|list|show|all)\b.*\b(?:cases?|compan(?:y|ies)|firms|businesses|applications)\b",
        low,
    ):
        return _listed(f"There {'is' if len(rows) == 1 else 'are'} {_count(len(rows), 'case')}, {len(waiting)} waiting for a decision:", rows, "There is no case yet.")  # fmt: skip
    return None


_EVERYDAY: Final = frozenset(re.findall(r"\S+", "best blue good safe cash bank loan case next last star city home farm food gold new very high fast full real true main open rice tea auto care tech life time rule risk paid sale"))  # fmt: skip
"""Short words that say something else too: they don't name a company by themselves."""


def _telling(word: str) -> bool:
    return len(word) > 4 or (len(word) == 4 and word not in _EVERYDAY)


def named_case(text: str, rows: Sequence[CaseRow]) -> CaseRow | None:
    """The one case whose name is in the question: the whole name, or a first word only one case has. A small typing
    mistake in a long first word is forgiven."""
    low = f" {re.sub(r'[^a-z0-9]+', ' ', text.lower())} "
    names = {r.case_id: re.sub(r"[^a-z0-9]+", " ", r.name.lower()).strip() for r in rows}
    whole = [r for r in rows if names[r.case_id] and f" {names[r.case_id]} " in low]
    if whole:  # the same name twice: the newest case, which comes first in the list
        return max(whole, key=lambda r: len(names[r.case_id]))
    first = [r for r in rows if _telling(names[r.case_id].partition(" ")[0]) and f" {names[r.case_id].partition(' ')[0]} " in low]  # fmt: skip
    if not first:
        heads = {n.partition(" ")[0]: i for i, n in names.items() if len(n.partition(" ")[0]) > 4}
        near = [m for w in low.split() if len(w) > 4 for m in get_close_matches(w, heads, 1, 0.88)]
        first = [r for r in rows if near and names[r.case_id].partition(" ")[0] == near[0]]
    return first[0] if len(first) == 1 else None


def _without_name(text: str, row: CaseRow) -> str:
    """The question without the company's name, so that the search looks for what was asked and not for the name."""
    parts = re.findall(r"[a-z0-9]+", row.name.lower())
    kept = [
        w
        for w in text.split()
        if not get_close_matches(re.sub(r"[^a-z0-9]", "", w.lower()), parts, 1, 0.88)
    ]
    return " ".join(kept) if len(kept) > 1 else text


def compared(text: str, rows: Sequence[CaseRow]) -> tuple[DeskLine, ...] | None:
    """Two or more companies named in full: what is stored about each, side by side."""
    low = f" {re.sub(r'[^a-z0-9]+', ' ', text.lower())} "
    found = [r for r in rows if f" {re.sub(r'[^a-z0-9]+', ' ', r.name.lower()).strip()} " in low]
    if len({r.name for r in found}) < 2:
        return None
    return tuple(
        DeskLine(
            _about(r) + (f" Cover after the loan {_cut(r.cover)}." if r.cover else ""), _link(r)
        )
        for r in found[:4]
    )


def _list(done: tuple[str, str, tuple[tuple[str, str], ...]]) -> DeskAnswer:
    head, none, found = done
    if not found:
        return DeskAnswer((DeskLine(none),), "CASES")
    lines = tuple(DeskLine(t, f"/cases/{i}" if i else None) for t, i in found[:SHOWN])
    more = (DeskLine(f"And {len(found) - SHOWN} more.", "/cases"),) if len(found) > SHOWN else ()
    return DeskAnswer((DeskLine(head), *lines, *more), "CASES")


_GAP = re.compile(r"\b(?:bank|sales?|differ\w*|mismatch\w*|gaps?|match\w*|apart|same)\b", re.I)


def who_did(text: str, rows: Sequence[CaseRow], now: datetime | None) -> DeskAnswer | None:
    """Who approved or rejected, and when."""
    if now is None:
        return None
    decided = [subjects.Decided(r.case_id, r.name, r.status, r.decided_by, r.decided_at, r.reason) for r in rows]  # fmt: skip
    done = subjects.who_decided(text, decided, now.astimezone(subjects.INDIA).date())
    return None if done is None else _list(done)


def over_all(text: str, rows: Sequence[CaseRow], now: datetime | None) -> DeskAnswer | None:
    """The lists that need a figure, a date or a paper of every case, and not only its grade and its state."""
    if (own := who_did(text, rows, now)) is not None:
        return own
    if (done := subjects.missing_papers(text, [(r.case_id, r.name, r.missing) for r in rows])) is not None:  # fmt: skip
        return _list(done)
    low = text.lower()
    if re.search(r"\bgst\b", low) and _GAP.search(low) and _ASKS.search(low) and not _MEANING.search(low):  # fmt: skip
        apart = sorted((r for r in rows if "GST_BANK_MISMATCH" in r.findings), key=lambda r: -r.gst_gap[0])  # fmt: skip
        say = tuple((f"{r.name}: {r.gst_gap[1]}" if r.gst_gap[1] else _about(r), r.case_id) for r in apart)  # fmt: skip
        return _list((f"{_count(len(apart), 'case')} with bank and GST not matching, the largest gap first:", "No case has bank and GST not matching.", say))  # fmt: skip
    figures: dict[str, list[subjects.Figure]] = {}
    for r in rows:
        for rule, value in r.figures.items():
            figures.setdefault(rule, []).append(subjects.Figure(r.case_id, r.name, value, rule in r.failed))  # fmt: skip
    if (done := subjects.over_cases(text, figures)) is not None:
        return _list(done)
    return None


_CALL_FIRST = re.compile(r"\b(?:whom?|which (?:customer|client|business|company|case|one))\b.*\b(?:call|phone|ring|contact|talk to|speak (?:to|with))\b.*\b(?:first|today|now|next)\b", re.I)  # fmt: skip
_ALL_APPROVED = re.compile(r"^(?!.*\bask)(?=.*\b(?:how (?:many|much)|number|count|total|sum|altogether|in all)\b)(?=.*\b(?:loans?|cases?|applications?|money|amount|we)\b).*\b(?:approved?|sanctioned)\b", re.I)  # fmt: skip
_NOT_ALL = re.compile(r"\b(?:can|could|may|allowed|limit|agents?|officers?|admin|who|by (?!all|every)|today|yesterday|days?|weeks?|months?|years?|since|grade|average|above|below|over|under|more|less|than|largest|smallest|reject\w*|declin\w*|waiting|why|not|percent)(?:\b|(?<= ))", re.I)  # fmt: skip
_ALL_ASKED = re.compile(r"^(?!.*\b(?:approved|blocked|pending|refused|sanctioned)\b)(?=.*\b(?:total|sum|how much|altogether|in all|together)\b)(?=.*\b(?:all|every\w*|together|altogether)\b).*\b(?:ask(?:s|ed|ing)?|request\w*|want(?:s|ed)?|appl(?:y|ied))\b", re.I)  # fmt: skip


def _sums(
    text: str, rows: Sequence[CaseRow], approved: tuple[int, int] | None, changed: int = 0
) -> tuple[DeskLine, ...] | None:
    """How many loans were approved and for how much, as on Sanctions; what all ask for, as on the Desk."""
    if _NOT_ALL.search(text):
        return None
    if _ALL_APPROVED.search(text) and approved is not None:
        done = [r for r in rows if r.status == "APPROVED"]
        head = f"{_count(approved[0], 'loan')} approved, {money(approved[1])} in all."
        if not approved[0]:
            return (DeskLine("No loan is approved yet.", "/sanctions"),)
        if changed:
            head += f" {changed} of them {'was' if changed == 1 else 'were'} changed after the approval and {'is' if changed == 1 else 'are'} not in this sum."
        return (DeskLine(head, "/sanctions"), *(DeskLine(_about(r), _link(r)) for r in done[:SHOWN]))  # fmt: skip
    if _ALL_ASKED.search(text):
        asked = sum(r.amount_paise or 0 for r in rows)
        return (DeskLine(f"All cases together ask for {money(asked)}.", "/desk"),)
    return None


_THIS = re.compile(r"\b(?:this|it|its|they|their)\b", re.I)
_THIS_CASE = re.compile(r"^\W*(?:please )?(?:can you |could you )?(?:tell (?:me )?(?:more )?about|summari[sz]e|(?:what is )?(?:the |a )?(?:summary|status|overview) of|what about|explain) (?:this|the open) (?:case|loan|application|business|company|file)(?: please)?\W*$", re.I)  # fmt: skip
"""The whole question is "tell me about this case": the open one answers. With anything more it is another question."""


def _this_case(row: CaseRow, ask_case: Callable[[str, str], Answer | None]) -> DeskAnswer:
    """The business, where its case stands and why, all from what is stored."""
    more = ask_case(row.case_id, "Summarise this case")
    lines = more.lines if more is not None and more.how != "NOT_FOUND" else ()
    return DeskAnswer((DeskLine(_why(row)), *(DeskLine(x.text) for x in lines)), "CASE", row.case_id, sure=True)  # fmt: skip


def _nothing() -> DeskAnswer:
    return DeskAnswer((DeskLine(f"I don't have an answer to that, and I won't guess. {OFFER_DESK}"),), "NOT_FOUND")  # fmt: skip


def _knows(card: Card, unknown: Collection[str], asked: Collection[str]) -> bool:
    """A word of the question that is in no fact at all (share, guarantor) says that we don't have this topic. The
    fact then needs more of the other words than there are unknown ones."""
    return not unknown or len(set(asked) & {*words(card.text), *words(card.keys)}) > len(unknown)


_POINTS = re.compile(
    r"\b([0-9]{1,3})\s*(?:points?|marks?)\b|\b(?:points?|marks?|score)\D{0,12}\b([0-9]{1,3})\b",
    re.I,
)


def grade_for(text: str, engine: Mapping[str, Any]) -> DeskAnswer | None:
    """The grade a number of points gives, read from the score card's own cuts. None when the question is not that."""
    found = _POINTS.search(text)
    if not found or not re.search(r"\b(grade|rating|band)\b", text, re.I) or _MEANING.search(text):
        return None
    points = int(found[1] or found[2])
    cuts = sorted(engine["grades"], key=lambda g: -g["min_points"])
    if points > 100 or not cuts:
        return None
    grade = next((g["grade"] for g in cuts if points >= g["min_points"]), cuts[-1]["grade"])
    scale = ", ".join(f"{g['grade']} from {g['min_points']}" for g in cuts)
    return DeskAnswer(
        (
            DeskLine(
                f"{points} points give grade {grade}, before any cap. Risk grade by points out of 100: {scale}.",
                "/engine",
            ),
        ),
        "POLICY",
    )


def look_up(text: str, engine: Mapping[str, Any], writer: Writer | None = None) -> DeskAnswer:
    """A rule of the policy, or how to do something. Found by search, never written from memory."""
    if (graded := grade_for(text, engine)) is not None:
        return graded
    rules = policy_cards(engine)
    helps = help_cards(len(rules) + 1)
    links = {c.card_id: h[1] for c, h in zip(helps, HELP, strict=True)}
    if (
        amount_in(text)
        and re.search(r"\b(loans?|lend|give|given|sanction\w*|credit|max\w*|limit)\b", text, re.I)
        and re.search(r"\b(lakhs?|lacs?|crores?|cr|rs|rupees|thousand)\b", text, re.I)
    ):
        text += " loan amount limit"  # "can a loan of 60 lakh be given": the limit on the amount holds the answer
    if (meant := next((c for c, about in zip(helps, _ABOUT, strict=True) if about.search(text)), None)) is not None:  # fmt: skip
        return DeskAnswer((DeskLine(meant.text, links[meant.card_id]),), "HELP")
    figure = _FIGURE.search(text) is not None
    text = _NUMBER.sub(
        " ", text
    )  # "cibil is 600": the 600 is no topic; the rule it is about holds the limit
    asked = set(words(text))
    everything = (*rules, *helps)
    known = {w for c in everything for w in (*words(c.text), *words(c.keys))}
    unknown = {w for w in asked if w not in known and not get_close_matches(w, known, 1, 0.84)}
    defining = bool(_MEANING.search(text))

    spread = Counter(w for c in everything for w in {*words(c.text), *words(c.keys)})

    def holds_the_term(card: Card) -> bool:
        """In "what is X", a word of X that belongs to one other fact (and is not in this one)
        says that the nearest rule is no definition of X: "working capital gap" is not the tenure rule."""
        mine = {*words(card.text), *words(card.keys)}
        return not defining or all(spread[w] != 1 for w in asked - unknown - mine)

    def search(pool: Sequence[Card]) -> list[tuple[Card, float]]:
        """A rule counts a little more than the points the same fact gives."""
        hits = [
            (c, s * (1.4 if "(POL-" in c.text else 1.0))
            for c, s, cover in rank(text, pool, guess_topic=False)
            if (figure or (asked - _SHARED) & {*words(c.text), *words(c.keys)})
            and cover >= MIN_COVER
            and _knows(c, unknown, asked)
            and holds_the_term(c)
        ]
        return sorted(hits, key=lambda h: -h[1])

    found = search(rules) if asked else []
    if not found:
        return _nothing()
    best = found[0][1]
    near = [c for c, s in found if s >= best * 0.85][:3]
    dropped = 0
    if writer and (raw := writer(text, near)):
        lines, dropped = check(raw, near, text)
        if lines:
            return DeskAnswer(tuple(DeskLine(x.text, "/engine") for x in lines), "MODEL", dropped=dropped)  # fmt: skip
    return DeskAnswer(tuple(DeskLine(c.text, "/engine") for c in near[:2]), "POLICY", dropped=dropped)  # fmt: skip


def _answer(
    question: str,
    rows: Sequence[CaseRow],
    engine: Mapping[str, Any],
    ask_case: Callable[[str, str], Answer | None],
    *,
    here: str | None = None,
    writer: Writer | None = None,
    now: datetime | None = None,
    page: str = "",
    approved: tuple[int, int] | None = None,
    changed: int = 0,
    first: Callable[[], DeskLine | None] = lambda: None,
) -> DeskAnswer:
    """`here`: the case page the question was asked on. `ask_case` answers from one case."""
    text = " ".join(question.split())[:MAX_QUESTION]
    parts = {w for r in rows for w in re.findall(r"[a-z0-9]+", r.name.lower())}
    fixed = normalised(text, parts)
    if ORDER.search(text) or SECRET.search(text) or ORDER.search(fixed) or SECRET.search(fixed):
        return DeskAnswer(
            (
                DeskLine(
                    "I guide, and you decide. I can't approve, reject, send, change or delete anything; a person does that on the case page. I never show passwords or keys."
                ),
            ),
            "REFUSED",
        )
    open_case = next((r for r in rows if r.case_id == here), None)
    if open_case is not None and _THIS_CASE.search(text):
        return _this_case(open_case, ask_case)
    if (own := _own_help(text, rows, engine, page, here)) is not None:
        return own
    text = fixed
    if _CALL_FIRST.search(text):
        line = first() or DeskLine("Nobody waits for you. Every finished case has a decision.", "/desk")  # fmt: skip
        return DeskAnswer((line,), "CASES", sure=True)
    if (
        named_case(text, rows) is None
        and (sums := _sums(text, rows, approved, changed)) is not None
    ):
        return DeskAnswer(sums, "CASES", sure=True)
    if (moved := subjects.effect_on_grade(text, engine)) is not None:
        return DeskAnswer((DeskLine(moved, "/engine"),), "POLICY")
    if subjects.asks_how_long(text):
        return DeskAnswer((DeskLine(subjects.how_long([r.run_ms for r in rows]), "/cases"),), "HELP")  # fmt: skip
    if FUTURE.search(text):
        return DeskAnswer((DeskLine(f"I don't predict the future. I can only show what the documents say today. {OFFER_DESK}"),), "NOT_FOUND")  # fmt: skip
    if (both := compared(text, rows)) is not None:
        return DeskAnswer(both, "CASES")
    named = named_case(text, rows)
    if named is not None and re.search(r"\bwhich (?:case|company|one)\b", text, re.I):
        named = None
    if named is not None and open_case is not None and named.name == open_case.name:
        named = open_case  # two cases of one business: the open one is meant
    target = named or open_case
    low = text.lower()
    if (told := subjects.explained(text)) is not None and (named is None or told[0] != subjects.HARD_AND_SOFT):  # fmt: skip
        return DeskAnswer((DeskLine(*told),), "HELP")
    if (
        target is None
    ):  # the companies are named, but not the case: the one case with a money circle that holds them
        inside = [r for r in rows if any(subjects.names_it(n, text) for n in r.circle)]
        target = inside[0] if len(inside) == 1 else None
    if subjects.top_of_nothing_here(text):
        return _nothing()
    if target is not None and subjects.about_companies(text) and (done := ask_case(target.case_id, text)) is not None and done.how != "NOT_FOUND":  # fmt: skip
        return DeskAnswer(tuple(DeskLine(x.text) for x in done.lines), "CASE", target.case_id, done.dropped)  # fmt: skip
    if _UPLOADING.search(
        text
    ):  # before the cases: "where do I upload the GST return" is no list of GST problems
        return look_up(text, engine)
    wanted = [named] if named is not None else rows
    this_one = here is not None and (_THIS.search(low) or (re.search(r"\bhere\b", low) and not re.search(r"\bcases\b", low)))  # fmt: skip
    if this_one and target is not None and (own := who_did(text, [target], now)) is not None:
        return own
    if not this_one and (listed := over_all(text, wanted, now)) is not None:
        return listed
    if named is None and target is not None and subjects.about_a_figure(text) and (done := ask_case(target.case_id, text)) is not None and done.how != "NOT_FOUND":  # fmt: skip
        return DeskAnswer(tuple(DeskLine(x.text) for x in done.lines), "CASE", target.case_id, done.dropped)  # fmt: skip
    if (
        named is not None
        and named.reason
        and ((_WHY.search(low) and _DECIDED.search(low)) or _WROTE.search(low))
    ):
        # what the officer wrote with a decision is stored, and is the answer to "why was it rejected"
        more = ask_case(named.case_id, _without_name(text, named))
        shown = (
            tuple(DeskLine(x.text) for x in more.lines)
            if more is not None and more.how != "NOT_FOUND"
            else ()
        )
        return DeskAnswer((DeskLine(_why(named), _link(named)), *shown), "CASE", named.case_id)
    if named is None:
        if not this_one and (lines := about_cases(text, rows)) is not None:
            return DeskAnswer(lines, "CASES")
        if (_RULE.search(text) or _HOW_TO.search(text)) and not re.search(
            r"\b(this|here|pass|passed|fail|failed)\b", text, re.I
        ):
            known = look_up(text, engine, writer)
            if known.how != "NOT_FOUND":
                return known
    about = (
        "Summarise this case"
        if named and TELL.search(text)
        else _without_name(text, named)
        if named
        else text
    )
    if target is not None and (done := ask_case(target.case_id, about)) is not None:
        if done.how != "NOT_FOUND":
            return DeskAnswer(tuple(DeskLine(x.text) for x in done.lines), "CASE", target.case_id, done.dropped)  # fmt: skip
        if named is not None:
            return DeskAnswer((DeskLine(_about(named), _link(named)),), "CASES", named.case_id) if _general(text, named) else _nothing()  # fmt: skip
    return look_up(text, engine, writer)


def _own_help(
    text: str, rows: Sequence[CaseRow], engine: Mapping[str, Any], page: str, here: str | None
) -> DeskAnswer | None:
    """A hello, a word, a page, a button or a polite text: our own help, only when nothing else is asked."""
    if (kind := guide.friendly(text)) is not None:
        return DeskAnswer((DeskLine(kind),), "HELP", sure=True)
    if named_case(text, rows) is not None:
        return None
    if meant := guide.words_meant(text, in_a_case=here is not None):
        cards = [c.text for c in policy_cards(engine)]
        limits = [next((x for x in cards if w.rule and f"({w.rule}," in x), "") for w in meant]
        lines = [
            DeskLine(f"{w.text} {x}".strip(), "/engine" if x else None)
            for w, x in zip(meant, limits, strict=True)
        ]
        return DeskAnswer(tuple(lines), "POLICY" if any(limits) else "HELP", sure=True)
    if (ours := guide.about_this_app(text)) is not None:
        return DeskAnswer((DeskLine(ours[0], ours[1] or None),), "HELP", sure=True)
    if (button := guide.button_meant(text)) is not None:
        return DeskAnswer((DeskLine(button.text, button.link or None),), "HELP", sure=True)
    if (shown := guide.page_meant(text, page)) is not None:
        return DeskAnswer((DeskLine(shown.text, shown.link or None),), "HELP", sure=True)
    if (often := guide.asked_often(text, in_a_case=here is not None)) is not None:
        return DeskAnswer((DeskLine(*often),), "HELP", sure=True)
    if (polite := guide.polite_text(text)) is not None:
        return DeskAnswer((DeskLine(polite),), "HELP", sure=True)
    return None


def _general(text: str, row: CaseRow) -> bool:
    """Only the name, or the name and a word like "status" or "safe": then the state of the case is the answer."""
    rest = set(words(_without_name(text, row)))
    return len(rest - set(words(row.name)) - _STATE_WORDS) == 0


_STATE_WORDS: Final = frozenset(words("status state blocked approved rejected waiting pending ready safe risky risk problem free grade amount decision result yet still why good clean"))  # fmt: skip


def ask_desk(
    question: str,
    rows: Sequence[CaseRow],
    engine: Mapping[str, Any],
    ask_case: Callable[[str, str], Answer | None],
    *,
    here: str | None = None,
    writer: Writer | None = None,
    now: datetime | None = None,
    page: str = "",
    approved: tuple[int, int] | None = None,
    changed: int = 0,
    first: Callable[[], DeskLine | None] = lambda: None,
) -> DeskAnswer:
    """`here`: the case page the question was asked on, `page`: the name of any page. `ask_case` answers from one case.
    `approved`: how many loans the register holds and their sum, `changed`: how many of them the sum leaves out. `first`: the first line of the Desk.
    An answer about something else than the question is not given."""
    done = _answer(question, rows, engine, ask_case, here=here, writer=writer, now=now, page=page, approved=approved, changed=changed, first=first)  # fmt: skip
    if done.sure or done.how in ("REFUSED", "NOT_FOUND") or done.lines[0].text in subjects.FIXED:
        return done
    text = normalised(" ".join(question.split())[:MAX_QUESTION], {w for r in rows for w in re.findall(r"[a-z0-9]+", r.name.lower())})  # fmt: skip
    if subjects.strays(text, " ".join(x.text for x in done.lines)):
        return _nothing()
    return done


__all__ = ["CaseRow", "DeskAnswer", "DeskLine", "ask_desk", "help_cards", "policy_cards"]
