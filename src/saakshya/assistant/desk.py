"""The helper on every page: questions about all cases, about the lending rules, and about using the app.

Three sources and nothing else: the stored results of the cases, the policy and score files the agents use, and a
short list of how-to answers. Lists and counts are worked out here. Rules and how-to answers are found by the same
search as the case questions. A local model, when there is one, may only word the facts that were found."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from saakshya.agents.cam_writer.words import RULES, rule_values
from saakshya.assistant.answer import MAX_QUESTION, MIN_COVER, ORDER, Answer, Writer, check
from saakshya.assistant.cards import FACTORS, Card, money
from saakshya.assistant.search import rank, words

GRADES: Final = "ABCDE"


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
        "who can approve decide permission officer human decision sanction",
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
        "Every action is in the audit trail, newest first. Each line is locked to the line before it, so a changed line is found.",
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

RULE_KEYS: Final[Mapping[str, str]] = {
    "POL-AMT-001": "maximum largest biggest loan amount limit cap crore how much",
    "POL-TEN-001": "maximum tenure years months long period repay time",
    "POL-DSCR-001": "dscr cover cash repay debt service emi minimum",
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
        (f"Risk grade by points out of 100: {grades}.", "grade score points how decided risk scale")
    )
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


_TOPIC: Final[tuple[tuple[str, tuple[str, ...], str], ...]] = (
    (r"circle|circular|round", ("CIRCULAR_TRADING", "ROUND_TRIPPING"), "money going round"),
    (r"hidden|invisible|inject", ("HIDDEN_TEXT", "INJECTION_PHRASE"), "hidden text in a file"),
    (r"gst|tax", ("GST_BANK_MISMATCH",), "bank and GST not matching"),
    (r"changed|edited|tamper|balance", ("BALANCE_BREAK", "TAMPER_METADATA"), "a changed number"),
    (r"kyc|identity|another company|wrong (?:name|paper)", ("KYC_IDENTITY_MISMATCH", "UDYAM_INVALID"), "a paper of another company"),
)  # fmt: skip
_CASES = re.compile(
    r"\b(cases?|loans?|businesses|applications?|customers?|borrowers?|which|who|desk|today|waiting|pending|my work|next|how many (?:are|were))\b",
    re.I,
)
GREETING: Final = re.compile(r"^\s*(hi|hello|hey|namaste|good (?:morning|afternoon|evening)|what can you do|help)\b[\s!.?]*$", re.I)  # fmt: skip
TELL: Final = re.compile(r"\b(tell me about|what about|status of|summary of|how is)\b", re.I)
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
        "AWAITING_APPROVAL": "blocked by a hard rule"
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


def _listed(head: str, rows: Sequence[CaseRow], none: str) -> tuple[DeskLine, ...]:
    if not rows:
        return (DeskLine(none),)
    more = [DeskLine(f"And {len(rows) - 5} more.", "/cases")] if len(rows) > 5 else []
    return (DeskLine(head), *(DeskLine(_about(r), _link(r)) for r in rows[:5]), *more)


def _count(n: int, one: str) -> str:
    return f"{n} {one}" if n == 1 else f"{n} {one}s"


def about_cases(text: str, rows: Sequence[CaseRow]) -> tuple[DeskLine, ...] | None:
    """Lists and counts over all cases. None when the question is not one of these."""
    low = text.lower()
    if not _CASES.search(low):
        return None
    graded = [r for r in rows if r.grade in tuple(GRADES)]
    waiting = [r for r in rows if r.status == "AWAITING_APPROVAL"]
    if re.search(r"\b(risk(?:iest|y)|highest risk|most risk|worst|most dangerous|weakest)\b", low):
        return _listed("Highest risk first, by hard rule, grade and points:", sorted(graded, key=_risk, reverse=True)[:3], "No case has a grade yet.")  # fmt: skip
    if re.search(r"\b(safest|lowest risk|least risk|best|strongest)\b", low):
        return _listed("Lowest risk first, by hard rule, grade and points:", sorted(graded, key=_risk)[:3], "No case has a grade yet.")  # fmt: skip
    if re.search(r"\b(largest|biggest|highest amount|most money)\b", low):
        return _listed("Largest loans asked for:", sorted((r for r in rows if r.amount_paise), key=lambda r: -(r.amount_paise or 0))[:3], "No case has an amount yet.")  # fmt: skip
    if re.search(r"\b(approved)\b", low):
        found = [r for r in rows if r.status == "APPROVED"]
        return _listed(f"{_count(len(found), 'case')} approved:", found, "No case is approved yet.")
    if re.search(r"\b(rejected|refused|declined)\b", low):
        found = [r for r in rows if r.status == "REJECTED"]
        return _listed(f"{_count(len(found), 'case')} rejected:", found, "No case is rejected yet.")
    if re.search(r"\b(blocked|stopped|can(?:not|'t) be approved)\b", low):
        found = [r for r in waiting if r.blocked]
        return _listed(f"{_count(len(found), 'case')} blocked by a hard rule:", found, "No waiting case is blocked.")  # fmt: skip
    if re.search(r"\b(missing|need(?:s|ing)?) (?:a |the |any |more )?(documents?|papers?|files?|statements?)\b", low):  # fmt: skip
        found = [r for r in rows if r.status in ("NEEDS_DOCS", "DRAFT", "UPLOADED")]
        return _listed(f"{_count(len(found), 'case')} still without all documents:", found, "No case waits for documents.")  # fmt: skip
    for pattern, codes, name in _TOPIC:
        if re.search(rf"\b(?:{pattern})", low) and re.search(r"\b(which|who|any|how many|cases?|list|show)\b", low):  # fmt: skip
            found = [r for r in rows if set(codes) & set(r.findings)]
            return _listed(f"{_count(len(found), 'case')} with {name}:", found, f"No case has {name}.")  # fmt: skip
    if re.search(r"\b(fraud|suspicious|flagged|cheat)", low):
        found = [r for r in rows if r.serious]
        return _listed(f"{_count(len(found), 'case')} with a serious finding:", found, "No case has a serious finding.")  # fmt: skip
    if re.search(r"\b(waiting|pending|my work|what (?:should|do) i do|do first|next|to do|to decide|need(?:s)? me)\b", low):  # fmt: skip
        clear = sorted(waiting, key=_risk)
        return _listed(f"{_count(len(waiting), 'case')} waiting for a decision, the clearest first:", clear, "Nothing waits for a decision.")  # fmt: skip
    if re.search(r"\b(total|altogether|sum)\b", low) and re.search(r"\b(money|amount|asked|value|loans?)\b", low):  # fmt: skip
        asked = sum(r.amount_paise or 0 for r in rows)
        return (DeskLine(f"All cases together ask for {money(asked)}.", "/desk"),)
    if re.search(r"\b(how many|number of|count|list|show|all)\b.*\bcases?\b", low):
        return _listed(f"There {'is' if len(rows) == 1 else 'are'} {_count(len(rows), 'case')}, {len(waiting)} waiting for a decision:", rows, "There is no case yet.")  # fmt: skip
    return None


def named_case(text: str, rows: Sequence[CaseRow]) -> CaseRow | None:
    """The one case whose name is in the question: the whole name, or a first word only one case has."""
    low = f" {re.sub(r'[^a-z0-9]+', ' ', text.lower())} "
    names = {r.case_id: re.sub(r"[^a-z0-9]+", " ", r.name.lower()).strip() for r in rows}
    whole = [r for r in rows if names[r.case_id] and f" {names[r.case_id]} " in low]
    if whole:  # the same name twice: the newest case, which comes first in the list
        return max(whole, key=lambda r: len(names[r.case_id]))
    first = [r for r in rows if len(names[r.case_id].partition(" ")[0]) > 4 and f" {names[r.case_id].partition(' ')[0]} " in low]  # fmt: skip
    return first[0] if len(first) == 1 else None


def look_up(text: str, engine: Mapping[str, Any], writer: Writer | None = None) -> DeskAnswer:
    """A rule of the policy, or how to do something. Found by search, never written from memory."""
    rules = policy_cards(engine)
    helps = help_cards(len(rules) + 1)
    links = {c.card_id: h[1] for c, h in zip(helps, HELP, strict=True)}
    asked = set(words(text))
    everything = (*rules, *helps)
    how_to = _HOW_TO.search(text) and not _RULE.search(text)

    def search(pool: Sequence[Card]) -> list[tuple[Card, float]]:
        """A rule counts a little more than the points the same fact gives."""
        hits = [
            (c, s * (1.4 if "(POL-" in c.text else 1.0))
            for c, s, cover in rank(text, pool, guess_topic=False)
            if cover >= MIN_COVER
        ]
        return sorted(hits, key=lambda h: -h[1])

    found = (search(helps) if how_to else []) or search(everything) if asked else []
    if not found:
        return DeskAnswer(
            (
                DeskLine(
                    "I don't have an answer to that. Ask about your cases, a lending rule, or how to use this app."
                ),
            ),
            "NOT_FOUND",
        )
    best = found[0][1]
    near = [c for c, s in found if s >= best * 0.85][:3]
    dropped = 0
    if writer and (raw := writer(text, near)):
        lines, dropped = check(raw, near, text)
        if lines:
            return DeskAnswer(tuple(DeskLine(x.text, links.get(near[0].card_id, "/engine")) for x in lines), "MODEL", dropped=dropped)  # fmt: skip
    first = near[0]
    keep = [c for c in near if c.topic == first.topic][: 1 if first.topic == "help" else 2]
    return DeskAnswer(
        tuple(DeskLine(c.text, links.get(c.card_id, "/engine")) for c in keep),
        "HELP" if first.topic == "help" else "POLICY",
        dropped=dropped,
    )


def ask_desk(
    question: str,
    rows: Sequence[CaseRow],
    engine: Mapping[str, Any],
    ask_case: Callable[[str, str], Answer | None],
    *,
    here: str | None = None,
    writer: Writer | None = None,
) -> DeskAnswer:
    """`here`: the case page the question was asked on. `ask_case` answers from one case."""
    text = " ".join(question.split())[:MAX_QUESTION]
    if ORDER.search(text):
        return DeskAnswer(
            (
                DeskLine(
                    "I can only answer questions. I can't approve, change or delete anything; a person does that on the case page."
                ),
            ),
            "REFUSED",
        )
    if GREETING.search(text):
        return DeskAnswer((DeskLine("Hello. Ask me about your cases, a lending rule, or how to use this app. For example: which case is the riskiest?"),), "HELP")  # fmt: skip
    named = named_case(text, rows)
    target = named or next((r for r in rows if r.case_id == here), None)
    if named is None:
        if (lines := about_cases(text, rows)) is not None and not (
            here and re.search(r"\b(this|it|its|they|their)\b", text, re.I)
        ):
            return DeskAnswer(lines, "CASES")
        if (_RULE.search(text) or _HOW_TO.search(text)) and not re.search(
            r"\b(this|here|pass|passed|fail|failed)\b", text, re.I
        ):
            known = look_up(text, engine, writer)
            if known.how != "NOT_FOUND":
                return known
    about = "Summarise this case" if named and TELL.search(text) else text
    if target is not None and (done := ask_case(target.case_id, about)) is not None:
        if done.how != "NOT_FOUND":
            return DeskAnswer(tuple(DeskLine(x.text) for x in done.lines), "CASE", target.case_id, done.dropped)  # fmt: skip
        if named is not None:
            return DeskAnswer((DeskLine(_about(named), _link(named)),), "CASES", named.case_id)
    return look_up(text, engine, writer)


__all__ = ["CaseRow", "DeskAnswer", "DeskLine", "ask_desk", "help_cards", "policy_cards"]
