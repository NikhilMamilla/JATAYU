"""Hetu, "The reason": the chat on the page of one case.

It puts four things around the search of `answer.ask`: a "why" gets four short parts (what was found, which rule or cap
it touches, what that means for the loan, what can be done), a question that follows ("which date?") stands on the
answer before it, some questions the cards can't answer get their own sentence, and below each answer stand two next
questions that were tried and do get an answer. Only stored results of this case, no internet, nothing is remembered
here: the screen sends back what the last answer was about.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any, Final, Literal

from saakshya.agents.cam_writer.words import CONSTRAINTS, rule_name
from saakshya.assistant.answer import MAX_QUESTION, ORDER, SECRET, Answer, Line, Writer, ask
from saakshya.assistant.cards import DOCS, FACTORS, MANDATORY, Card, money
from saakshya.assistant.search import normalised
from saakshya.assistant.subjects import INDIA, names_it
from saakshya.assistant.tools import plan, table_row
from saakshya.assistant.way import FINDINGS, Step, cap_words, in_the_way

State = Literal["blocked", "ready", "papers", "decided"]
DECIDED: Final[Mapping[str, str]] = {"APPROVED": "approved", "REJECTED": "rejected", "SENT_BACK": "sent back"}  # fmt: skip
STARTERS: Final[Mapping[State, tuple[str, ...]]] = {
    "blocked": ("Why is it blocked?", "Why is the grade what it is?", "Did any page look edited?", "What should I tell the customer now?"),
    "ready": ("Summarise this in 2 lines", "Why is the grade what it is?", "Can they repay if sales fall by 10%?", "Who are the biggest customers?"),
    "papers": ("What stops this loan?", "Which papers are missing?", "How much did they ask for?", "What should I tell the customer now?"),
    "decided": ("Why was it decided this way?", "Summarise this in 2 lines", "What should I tell the customer now?", "Why is the grade what it is?"),
}  # fmt: skip
_MORE: Final = (
    "Why is it blocked?",
    "What stops this loan?",
    "Show me the rows",
    "What should I tell the customer now?",
    "Why is the grade what it is?",
    "If all soft objections are answered, can I approve?",
    "Which papers are missing?",
    "Can they repay if sales fall by 10%?",
    "Did any page look edited?",
    "How much did they ask for?",
    "Summarise this in 2 lines",
)
"""What to offer below an answer, the most useful first. Only what gets an answer in this case is shown."""


@dataclass(frozen=True, slots=True)
class Known:
    """What the chat may read: the stored results of one case."""

    case: Mapping[str, Any]
    cards: tuple[Card, ...]
    review: Mapping[str, Any]
    """The results of the last run; empty when there are none."""
    risk: Mapping[str, Any] | None = None
    papers: tuple[str, ...] = ()
    statements: tuple[Any, ...] = ()
    names: tuple[tuple[str, str, str], ...] = ()
    """(paper, the name printed in it, where)"""
    policy: Mapping[str, Any] = field(default_factory=dict)
    reasons: Mapping[str, str] = field(default_factory=dict)
    """Rule -> why the policy has it."""
    writer: Writer | None = None

    @property
    def name(self) -> str:
        return self.case.get("applicant_label") or "The business"


@dataclass(frozen=True, slots=True)
class Told:
    answer: Answer
    about: str
    """The question this answer stands on. The next question may point to it; empty: nothing to point to."""
    next: tuple[str, ...] = ()


def state(known: Known) -> State:
    if known.case.get("status") in DECIDED:
        return "decided"
    if not known.review:
        return "papers"
    return "blocked" if known.review["blocking"]["blocked"] else "ready"


def starters(known: Known) -> tuple[str, ...]:
    return STARTERS[state(known)]


# ---- a question that points to the answer before it

_FILL = r"(?:and|but|so|ok|okay|please|then|now|can|could|you|put|on|the|screen|me|us|to|of|for|all|a|an|bit|some|just|also|is|was|were|are|did|do|does|it|this|that|those|these|them|they|there|here|again|happen|happened|behind|exactly|show|see|give|list|display|open|want|i|which|what|in|bank)"  # fmt: skip
_ROWS = r"(?:rows?|entries|entry|transactions?|payments?|lines?|proof)"
_DATES = r"(?:when|dates?|days?)"
_WHY_WORD = r"(?:why|reason|explain|more|how come|how so|enduku|kyun?|kyon|wajah)"
_ONLY: Final = {k: re.compile(rf"^\W*(?:(?:{_FILL}|{word})\b\W*)*$", re.I) for k, word in (("rows", _ROWS), ("dates", _DATES), ("why", _WHY_WORD))}  # fmt: skip
_HAS: Final = {k: re.compile(rf"\b{word}\b", re.I) for k, word in (("rows", _ROWS), ("dates", _DATES), ("why", _WHY_WORD))}  # fmt: skip
_POINTS = re.compile(r"\b(?:that|this|it|those|these|them)\b", re.I)
_VAGUE = re.compile(r"^\W*(?:(?:and|but|so|ok|okay|then|what|how|who|about|with|is|was|the|of|mean|means|does|do|you|by)\b\W*)*\b(?:that|this|it|those|these)\b\W*(?:(?:mean|means|then|one|now|again)\b\W*)*$", re.I)  # fmt: skip


def _points_back(text: str) -> str | None:
    for kind in ("rows", "dates", "why"):
        if _HAS[kind].search(text) and _ONLY[kind].match(text):
            return kind
    return "vague" if _VAGUE.match(text) else None


def _facts(*lines: Line) -> Answer:
    return Answer(lines, "FACTS")


def _asks_back(known: Known) -> Told:
    first, second = starters(known)[:2]
    offer = {"blocked": "why it is blocked, or why the grade is what it is", "ready": "the whole case, or the grade", "papers": "what stops the loan, or which papers are missing", "decided": "the decision, or the whole case"}[state(known)]  # fmt: skip
    line = Line(f"I am not sure what you mean by that. Do you mean {offer}?", ())
    return Told(Answer((line,), "ASKS"), "", (first, second))


def _rows_of(known: Known, answer: Answer) -> list[Any]:
    ids = {e for x in answer.lines for e in x.ev_ids} | {r["ev_id"] for r in answer.rows}
    rows = {t.ev_id: t for s in known.statements for t in s.transactions if t.ev_id in ids}
    return sorted(rows.values(), key=lambda t: (t.txn_date, t.ev_id))[:50]


def _list(items: Sequence[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def _day(d: Any) -> str:
    return f"{d.day} {d:%B %Y}"


def _follow(kind: str, known: Known, after: str) -> Answer | None:
    """The answer to "why", "which date?" or "show me the rows", on the answer before. None: there is none."""
    before = _answer(after, known) if after else None
    if before is None or before.how in ("NOT_FOUND", "REFUSED"):
        return None
    if kind == "why":
        return _why_again(known, after, before)
    rows = _rows_of(known, before)
    if not rows:
        return _facts(Line("That answer does not come from bank rows. Press its source to see where it stands in the papers.", ()))  # fmt: skip
    ids = tuple(t.ev_id for t in rows)
    if kind == "rows":
        one = len(rows) == 1
        text = f"{len(rows)} bank row{' stands' if one else 's stand'} behind that answer."
        return Answer((Line(text, ids),), "FACTS", tuple(table_row(t) for t in rows))
    days = list(dict.fromkeys(_day(t.txn_date) for t in rows))
    if len(days) == 1:
        text = f"It was on {days[0]}."
    elif len(days) <= 12:
        text = f"The dates are {_list(days)}."
    else:
        text = f"On {len(days)} days, from {days[0]} to {days[-1]}."
    return _facts(Line(text, ids))


# ---- why, in four parts


def _can(step: Step) -> str:
    todo = step.todo.replace("Reject the case", "reject it")
    return f"You can {todo[0].lower()}{todo[1:]}"


def _decided(known: Known) -> str | None:
    word = DECIDED.get(known.case.get("status", ""))
    if word is None:
        return None
    last = known.case.get("last_decision") or {}
    when = ""
    if last.get("decided_at"):
        at = datetime.fromisoformat(str(last["decided_at"]).replace("Z", "+00:00"))
        when = f" on {_day(at.astimezone(INDIA))}"
    return f"{word}{when}"


def _title(name: str) -> str:
    return name.title() if name.isupper() else name


def _found(known: Known, step: Step) -> Line:
    """The first part. A money circle is told with its amount, its days and its companies."""
    if step.text == FINDINGS["CIRCULAR_TRADING"].text:
        for f in known.review["findings"]:
            if c := f.get("money_circle"):
                others = [_title(p["label"]) for p in c["parties"] if not p.get("is_applicant")]
                return Line(f"Money went in a circle: {money(c['amount_paise'])} left {known.name} and came back in {c['elapsed_days']} days, through {_list(others)}.", tuple(f["ev_ids"]))  # fmt: skip
    return Line(step.text, step.ev_ids)


def _held(known: Known) -> tuple[str, str] | None:
    """The cap that holds the grade: (what it comes from, the grade)."""
    caps = [c for c in (known.risk or {}).get("caps", ()) if c["capped_at"] == known.risk["grade"]] if known.risk else []  # fmt: skip
    return (cap_words(caps[0]["cap_code"]), caps[0]["capped_at"]) if caps else None


def _hard_rules(known: Known) -> list[Mapping[str, Any]]:
    return [r for r in known.review.get("policy_results", ()) if r["rule_kind"] == "HARD" and r["outcome"] != "PASS"]  # fmt: skip


def _no_result(known: Known) -> Answer:
    """There is no finished analysis: say what is missing."""
    status = known.case.get("status", "")
    missing = [DOCS[d] for d in MANDATORY if d not in known.papers]
    if status in ("QUEUED", "RUNNING"):
        return _facts(Line("The analysis is still running. Ask again when it is finished.", ()))
    if not missing:
        return _facts(Line("All papers are here, but there is no finished analysis yet.", ()), Line("There is no grade and no loan amount yet.", ()), Line("You can start the analysis.", ()))  # fmt: skip
    one = len(missing) == 1
    return _facts(
        Line(f"The {_list(missing)} {'is' if one else 'are'} missing.", ()),
        Line(f"Every case needs {len(MANDATORY)} papers, so the agents stopped.", ()),
        Line("There is no grade and no loan amount yet.", ()),
        Line(f"You can ask the customer for {'it, upload it' if one else 'them, upload them'} and start the analysis again.", ()),
    )  # fmt: skip


def _why_state(known: Known, *, deeper: bool = False) -> Answer:
    if not known.review:
        return _no_result(known)
    steps = in_the_way(known.review)
    hard = [s for s in steps if s.kind in ("PAPER", "STUCK")]
    soft = [s for s in steps if s.kind in ("ANSWER", "LOAN")]
    done = _decided(known)
    end = f"It is already decided: {done}." if done else ""
    rules, held = _hard_rules(known), _held(known)
    if not known.review["blocking"]["blocked"] and not hard:
        passed = known.review["policy_results"]
        good = sum(r["outcome"] == "PASS" for r in passed)
        return _facts(
            Line("Nothing serious was found.", ()),
            Line(f"{good} of {len(passed)} rules passed.", ()),
            Line(f"Nothing blocks {known.name}.", ()),
            Line(end or "You decide: approve it, reject it, or send it back.", ()),
        )
    top = (hard or soft or list(steps))[: 2 if hard else 1]
    first = _found(known, top[0])
    if len(top) == 2:
        first = replace(first, text=f"{first.text} {top[1].text}")
    grade = f"the grade is held at {held[1]}" if held else ""
    if hard and rules:
        names = _list([f'"{rule_name(r["rule_id"])}"' for r in rules])
        verb = f"the hard rule {names} fails" if len(rules) == 1 else f"the hard rules {names} fail"
        critical = any(f["severity"] == "CRITICAL" and f["agent"] != "policy" for f in known.review["findings"])  # fmt: skip
        text = f"That is a critical finding, so {verb}" if critical else f"{verb[0].upper()}{verb[1:]}"  # fmt: skip
        rule = Line(text + (f" and {grade}." if grade else "."), tuple(rules[0]["ev_ids"]))
    elif hard:
        rule = Line("That is an objection, and nobody can answer it away." + (f" And {grade}." if grade else ""), ())  # fmt: skip
    else:
        rule = Line("That is an objection. No hard rule stops the loan" + (f", but {grade}." if grade else "."), ())  # fmt: skip
    if hard:
        means = "Nobody can approve this loan."
    else:
        n = known.review["blocking"]["open_objections"]
        means = f"You have to answer {n} open objection{'' if n == 1 else 's'} before you can approve."  # fmt: skip
    if deeper and rules and (why := known.reasons.get(rules[0]["rule_id"])):
        means = f"The rule is there for this reason: {why}"
    return _facts(first, rule, Line(means, ()), Line(end or _can(top[0]), ()))


def _why_grade(known: Known) -> Answer:
    risk = known.risk
    if not known.review or not risk or risk["grade"] == "INCONCLUSIVE":
        return _no_result(known) if not known.review else _facts(Line("There is no grade, because too much is not known.", ()))  # fmt: skip
    held, points = _held(known), f"{risk['score_points']} of {risk['max_points']}"
    rate = known.policy.get("rate_by_grade", {}).get(risk["grade"])
    steps = in_the_way(known.review)
    if held:
        serious = next((s for s in steps if s.text in _SERIOUS), steps[0] if steps else None)
        first = _found(known, serious) if serious else Line("A finding is open.", ())
        second = f"{held[0][0].upper()}{held[0][1:]} caps the grade at {held[1]}, whatever the points say: {points}."  # fmt: skip
        last = _can(serious) if serious else "You can read the finding on the Summary tab."
    else:
        lost = [f for f in risk["factors"] if f["points"] < f["max_points"]]
        lost.sort(key=lambda f: f["points"] - f["max_points"])
        named = [f"{next((v[0] for k, v in FACTORS.items() if f['factor_code'].startswith(k)), 'another figure')} ({f['points']} of {f['max_points']})" for f in lost[:2]]  # fmt: skip
        most = f"The most points were lost at: {_list(named)}." if named else "Nothing was taken off."  # fmt: skip
        first = Line(f"The case has {points} points. {most}", tuple(e for f in risk["factors"] for e in f["ev_ids"])[:12])  # fmt: skip
        second = f"No finding holds the grade down, so the points decide: grade {risk['grade']}."
        last = "Only new papers and a new analysis can change the grade."
    if _hard_rules(known):
        means = "Nobody can approve this loan."
    elif rate:
        means = f"With grade {risk['grade']} the interest is {rate / 100:g}% a year."
    else:
        means = f"The grade is {risk['grade']}."
    return _facts(first, Line(second, ()), Line(means, ()), Line(last, ()))


_SERIOUS: Final = frozenset(t.text for t in FINDINGS.values())


def _why_loan(known: Known) -> Answer | None:
    asked, p = known.case.get("requested_amount_paise"), known.review.get("proposal")
    if not asked or not p or p["amount_paise"] >= asked:
        return None
    held = CONSTRAINTS.get(p["binding_constraint"], "a rule")
    return _facts(
        Line(f"{money(asked)} was asked for, and {money(p['amount_paise'])} is proposed.", ()),
        Line(f"The amount is limited by {held}.", ()),
        Line(f"The EMI is {money(p['emi_paise'])} for {p['tenure_months']} months.", ()),
        Line("You can try another amount or time with the sliders on the Tools tab.", ()),
    )


def _why_decided(known: Known) -> Answer | None:
    done, last = _decided(known), known.case.get("last_decision") or {}
    if done is None:
        return None
    who = last.get("decided_by_name") or "An officer"
    word, _, when = done.partition(" on ")
    verb = f"{word.replace('sent back', 'sent')} it{' back' if word == 'sent back' else ''}"
    wrote = f'The reason that was written: "{last["reason_text"]}"' if last.get("reason_text") else "No reason is stored."  # fmt: skip
    found = _why_state(known).lines[0]
    lines = [Line(f"{who} {verb}{f' on {when}' if when else ''}.", ()), Line(wrote, ()), found]
    if word == "sent back":
        lines.append(Line("A new paper and a new analysis bring it back to you.", ()))
    return _facts(*lines)


_WHY = re.compile(r"\b(?:why|reasons?|because|enduku|kyun?|kyon|wajah|how come)\b|\bwhat (?:is )?(?:stop\w*|block\w*|hold\w*|prevent\w*)\b", re.I)  # fmt: skip
_OF_STATE = re.compile(r"\b(?:block\w*|stop\w*|approv\w*|say yes|reject\w*|refus\w*|cannot|can'?t|cant|problems?|like this|stuck|not possible|hold\w*|decided?|decision|this loan|this case|no grade)\b", re.I)  # fmt: skip
_OF_DECISION = re.compile(r"\b(?:was|were|did|has|have)\b.*\b(?:decid\w*|decision|reject\w*|approv\w*|sen[dt] (?:it )?back|refus\w*)\b|\b(?:rejected|sent back)\b", re.I)  # fmt: skip
_NOT_POSSIBLE = re.compile(r"\b(?:cannot|can'?t|cant|could ?n[o']t|could not|not|block\w*)\b", re.I)
_OF_ONE_THING = re.compile(r"\b(?:kyc|pan|gst\w*|udyam|cheques?|bounc\w*|cover|dscr|cash|score|cibil|sector|payers?|buyers?|customers?|suppliers?|emi|interest|rates?|agents?|statements?|figures?|sales|paid|paying|objections?|memo|person|system)\b", re.I)  # fmt: skip
_GRADE = re.compile(r"\b(?:grade|rating|points)\b", re.I)
_SMALLER = re.compile(r"\b(?:less|smaller|lower|reduced|only|not (?:the )?(?:full|whole))\b", re.I)


def _why(text: str, known: Known) -> Answer | None:
    if not _WHY.search(text) or _OF_ONE_THING.search(text) or any(
        names_it(_title(p["label"]), text)
        for f in known.review.get("findings", ())
        for p in (f.get("money_circle") or {}).get("parties", ())
        if not p.get("is_applicant")
    ):  # fmt: skip
        return None
    if _OF_DECISION.search(text) and not _NOT_POSSIBLE.search(text) and (done := _why_decided(known)):  # fmt: skip
        return done
    if _GRADE.search(text):
        return _why_grade(known)
    if re.search(r"\b(?:loan|amount)\b", text, re.I) and _SMALLER.search(text):
        return _why_loan(known)
    return _why_state(known) if _OF_STATE.search(text) else None


def _why_again(known: Known, after: str, before: Answer) -> Answer | None:
    """ "And why is that?": the reason behind the answer before, when it has one."""
    topics = {c.text: c.topic for c in known.cards}
    seen = {topics.get(x.text) for x in before.lines}
    asked_why = _WHY.search(after) is not None
    if _GRADE.search(after) or seen == {"grade"}:
        return _why_grade(known)
    if seen == {"loan"} and (smaller := _why_loan(known)):
        return smaller
    if asked_why or seen & {"decision", "fraud", "objections", "rules"}:
        return _why_state(known, deeper=asked_why)
    return None


# ---- questions the cards can't answer by themselves

_OWNER = re.compile(r"\b(?:owners?|proprietor|promoters?|directors?|partners?|malik|yajamani)\b|\bwho (?:runs|owns|owned)\b|\b(?:whose|what|which) name\b.*\b(?:shop|business|firm|company|case)\b|\bin whose name\b|\bwhose (?:shop|business|firm|company)\b", re.I)  # fmt: skip
_EDITED = re.compile(r"\b(?:edit\w*|tamper\w*|forg(?:ed|ery)|genuine|real papers?|photoshop\w*|manipulat\w*|altered|fake (?:papers?|documents?|pdfs?|files?))\b|\b(?:papers?|documents?|files?|pdfs?|pages?)\b.*\bchanged\b", re.I)  # fmt: skip
_ACCOUNT = re.compile(r"\b(?:account|acct|a/c|ac|khata)\b\W*(?:no|num|number|nos|numbers)\b|\b(?:number|no) of (?:the |their )?(?:bank )?account\b", re.I)  # fmt: skip
_TELL_THEM = re.compile(r"\b(?:tell|inform|say to|write to|message|reply|notify|mail|email|communicate|convey)\b.*\b(?:customers?|owners?|them|him|her|applicants?|borrowers?|client|party)\b|\b(?:customers?|owners?|applicants?)\b.*\b(?:be told|informed|know the (?:result|decision))\b", re.I)  # fmt: skip
_SALES_FALL = re.compile(r"\b(?:sales?|turnover|business|income|revenue)\b.{0,20}\b(?:fall\w*|drops?|dropp\w*|go(?:es)? down|down|decreas\w*|reduc\w*|less|lower|declin\w*|slow\w*|shrink\w*)\b|\b(?:fall|drop|decrease|decline) in (?:sales?|turnover|revenue|income)\b", re.I)  # fmt: skip
_IF = re.compile(r"\b(?:if|when|even|suppose|after|with)\b", re.I)
_PERCENT = re.compile(r"\b(\d{1,2})\s*(?:%|percent|per ?cent|pct)", re.I)
_ANSWERED = re.compile(r"\bobjections?\b.*\b(?:answer\w*|clear\w*|clos\w*|resolv\w*|settl\w*|explain\w*)\b|\b(?:answer\w*|clear\w*|clos\w*|resolv\w*|settl\w*|explain\w*)\b.*\bobjections?\b", re.I)  # fmt: skip
_THEN_YES = re.compile(r"\b(?:approv\w*|go(?:es)? through|pass\w*|sanction\w*|possible|then|yes|okay)\b", re.I)  # fmt: skip
_LINES = re.compile(r"\bin (?:just |only )?(a|one|two|three|four|[1-4]) (?:short |simple )?(?:lines?|sentences?|points?)\b", re.I)  # fmt: skip
_COUNT: Final = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4}
_FILE_CHECKS: Final = ("TAMPER_METADATA", "HIDDEN_TEXT", "ACTIVE_CONTENT", "INJECTION_PHRASE", "BALANCE_BREAK")  # fmt: skip


def _owner(known: Known) -> Answer:
    printed: dict[str, list[tuple[str, str]]] = {}
    for paper, name, ev in known.names:
        printed.setdefault(_title(name), []).append((paper, ev))
    lines = [
        Line(f"The papers are in the name {name} ({_list(list(dict.fromkeys(p for p, _ in where)))}).", tuple(e for _, e in where if e))
        for name, where in list(printed.items())[:3]
    ]  # fmt: skip
    return _facts(*lines, Line("They do not name the owner. Ask the customer who owns the business, and for a paper that shows it.", ()))  # fmt: skip


def _edited(known: Known) -> Answer:
    if not known.review:
        return _facts(Line("The checks of the files run with the analysis, and that is not finished for this case. So I can't say.", ()))  # fmt: skip
    found = {f["code"]: f for f in known.review["findings"] if f["code"] in _FILE_CHECKS}
    what = Line("Every file is checked for signs of a later change, for hidden text and for programs inside, and the bank statement for rows that do not add up.", ())  # fmt: skip
    if not found:
        return _facts(what, Line(f"Nothing was found in the {len(known.papers)} files. That does not prove that a paper is real: a new, clean copy with false figures can pass.", ()))  # fmt: skip
    steps = {s.text: s for s in in_the_way(known.review)}
    lines = []
    for code, f in found.items():
        topic = FINDINGS[code]
        step = next((s for s in steps.values() if s.todo.startswith(topic.todo)), None)
        text = step.text if step else topic.text
        lines.append(Line(f"{text} {topic.todo}", tuple(f["ev_ids"])))
    return _facts(what, *lines)


def _account(known: Known) -> Answer:
    lines = []
    for s in known.statements:
        if s.holder_role == "APPLICANT" and s.account_no_masked:
            bank = f" at {s.bank_name}" if s.bank_name else ""
            lines.append(Line(f"The bank account of {known.name} is {s.account_no_masked}{bank}.", ()))  # fmt: skip
    if lines:
        return _facts(*lines[:2], Line("Only the last four digits are stored. The full number stands in the bank statement itself.", ()))  # fmt: skip
    if known.statements:
        return _facts(Line("The account number could not be read from the bank statement.", ()))
    return _facts(Line("There is no bank statement in this case, so no account number is known.", ()))  # fmt: skip


def _tell_the_customer(known: Known) -> Answer:
    where = 'A ready text stands in the box "Tell the customer" on this page, in English, Telugu and Hindi.'  # fmt: skip
    send = "Read it, change it if you want, and press Send. An analyst can't send it."
    if state(known) == "decided":
        return _facts(Line(where, ()), Line(send, ()))
    if known.case.get("status") == "NEEDS_DOCS":
        return _facts(Line("Ask for the missing papers. " + where, ()), Line(send, ()))
    return _facts(Line("Decide first. Then a ready text for the customer appears on this page.", ()), Line("Don't tell the customer what the checks found: it would show a dishonest one what to change.", ()))  # fmt: skip


def _if_sales_fall(text: str, known: Known) -> Answer | None:
    proposal = known.review.get("proposal")
    if not proposal or not known.policy:
        return None
    pct = min(int(m[1]) if (m := _PERCENT.search(text)) else 10, 50)
    done = plan(known.review, proposal["amount_paise"], proposal["tenure_months"], sales_fall_pct=pct, **known.policy)  # fmt: skip
    if done is None or done.sales is None:
        return Answer((Line("I can't work that out: the sales or the yearly cash are not known in this case.", ()),), "CALCULATED")  # fmt: skip
    s, need = done.sales, known.policy["floor_text"]
    until = "It does not hold even with the sales of today."
    if s.holds_until_pct is not None:
        until = f"If the costs fall with the sales, it holds until the sales fall by about {s.holds_until_pct}%."
        until += " If no cost falls at all, " + ("I can't say: the bank shows less sales in a year than the free cash on paper." if s.strict_until_pct is None else f"only until about {s.strict_until_pct}%. The truth lies between the two.")  # fmt: skip
    return Answer(
        (
            Line(f"If sales fall by {pct}% and the costs fall with them, the cash covers the debts {s.cover_text} times. {need} is needed, so the loan would {'still hold' if s.holds else 'not hold'}.", done.ev_ids),
            Line(f"{until} This is a sum, not a forecast.", ()),
        ),
        "CALCULATED",
    )  # fmt: skip


def _if_answered(known: Known) -> Answer:
    if not known.review:
        return _no_result(known)
    open_ = known.review["blocking"]["open_objections"]
    rules = _hard_rules(known)
    if rules:
        names = _list([f'"{rule_name(r["rule_id"])}"' for r in rules])
        return _facts(Line(f"No. {'the hard rules' if len(rules) > 1 else 'the hard rule'} {names} still {'fail' if len(rules) > 1 else 'fails'}, and nobody can answer that away.".replace("No. the", "No. Then the"), tuple(rules[0]["ev_ids"])), Line("The objections are answered by you, not by the customer. You can reject the case or send it back.", ()))  # fmt: skip
    if known.review["blocking"]["open_hard"]:
        return _facts(Line("No. One objection is of the kind that nobody can answer away.", ()), Line("You can reject the case or send it back for a new paper.", ()))  # fmt: skip
    if open_:
        return _facts(Line(f"Yes. {open_} objection{' is' if open_ == 1 else 's are'} open, and no hard rule stops the loan. After your answers you can approve, reject or send it back.", ()))  # fmt: skip
    return _facts(Line("Nothing is open in this case. You can decide now.", ()))


def _short(text: str, known: Known) -> Answer | None:
    """As many lines as were asked for: the state first, then the loan, the grade and the worst finding."""
    if not (m := _LINES.search(text)):
        return None
    wanted = int(m[1]) if m[1].isdigit() else _COUNT[m[1].lower()]
    order = ("decision", "loan", "grade", "fraud")
    cards = [c for t in order for c in [next((c for c in known.cards if c.topic == t), None)] if c]
    return Answer(tuple(Line(c.text, c.ev_ids) for c in cards[:wanted]), "FACTS")


def _own(text: str, known: Known) -> Answer | None:
    if _ANSWERED.search(text) and _IF_THEN.search(text) and _THEN_YES.search(text):
        return _if_answered(known)
    if _SALES_FALL.search(text) and _IF.search(text) and (fell := _if_sales_fall(text, known)):
        return fell
    if (short := _short(text, known)) is not None:
        return short
    if _ACCOUNT.search(text):
        return _account(known)
    if _TELL_THEM.search(text):
        return _tell_the_customer(known)
    if _OWNER.search(text) and not _other_party(text, known):
        return _owner(known)
    if _EDITED.search(text):
        return _edited(known)
    return _why(text, known)


_IF_THEN = re.compile(r"\b(?:if|suppose|once|after|when|assuming)\b", re.I)


def _other_party(text: str, known: Known) -> bool:
    """Another company of this case is named, or meant: then it is not about the owner of this business."""
    if re.search(r"\b(?:these|those|other|same|common) (?:\w+ )?(?:compan\w+|owners?|firms|businesses)\b", text, re.I):  # fmt: skip
        return True
    own = known.name.lower()
    names = {_title(t.counterparty_raw or "") for s in known.statements for t in s.transactions}
    return any(n and n.lower() != own and names_it(n, text) for n in names)


# ---- the question


def _answer(text: str, known: Known) -> Answer:
    """One question by itself, without what was said before."""
    fixed = normalised(text)
    if not any(p.search(t) for p in (ORDER, SECRET) for t in (text, fixed)):
        if (own := _own(fixed, known)) is not None:
            return own
        if _points_back(fixed) == "why" and not _POINTS.search(fixed):  # only "why?"
            return _why_state(known)
    policy = known.policy or None
    return ask(text, known.cards, statements=known.statements, review=known.review or None, policy=policy, writer=known.writer)  # fmt: skip


def _same(a: str, b: str) -> bool:
    return re.sub(r"\W+", " ", a.lower()).strip() == re.sub(r"\W+", " ", b.lower()).strip()


def _next(known: Known, question: str, about: str, now: Answer) -> tuple[str, ...]:
    """Two questions that were tried and do get an answer of their own."""
    quiet = replace(known, writer=None)
    said = {now.lines[0].text}
    out: list[str] = []
    for q in _MORE:
        if _same(q, question) or _same(q, about):
            continue
        if (q == _MORE[0]) != (state(known) == "blocked") and q in _MORE[:2]:
            continue  # "why is it blocked" only when it is
        if q == "Show me the rows":
            if now.rows or not about or not _rows_of(known, now):
                continue
            out.append(q)
        else:
            done = _answer(q, quiet)
            if done.how in ("NOT_FOUND", "REFUSED", "ASKS") or done.lines[0].text in said:
                continue
            said.add(done.lines[0].text)
            out.append(q)
        if len(out) == 2:
            break
    return tuple(out)


def tell(question: str, known: Known, *, after: str = "") -> Told:
    """`after`: what the last answer was about, as `Told.about` said it. A question by itself starts anew."""
    text = " ".join(question.split())[:MAX_QUESTION]
    after = " ".join(after.split())[:MAX_QUESTION]
    kind = _points_back(normalised(text))
    if kind and (after or _POINTS.search(text) or kind == "dates"):
        done = None if kind == "vague" else _follow(kind, known, after)
        if done is None:
            return _asks_back(known)
        return Told(done, after, _next(known, text, after, done))
    done = _answer(text, known)
    about = "" if done.how in ("NOT_FOUND", "REFUSED") else text
    return Told(done, about, _next(known, text, about, done))


__all__ = ["STARTERS", "Known", "Told", "starters", "state", "tell"]
