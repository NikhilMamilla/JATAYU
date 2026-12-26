"""What changed between two finished runs of one case. It compares stored results and decides nothing.

A problem is the same when its kind is the same; whether the bank rows behind it are the same too is said in words.
Rows are compared by what they say (day, name, amount), because a new file gives them new numbers. "Gone" is said only
when the check could be made again: a paper that is missing now, a statement about other days or a part of the analysis
that stopped is no improvement."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Final, Literal, NamedTuple

from saakshya.agents.cam_writer.words import rule_name
from saakshya.assistant.cards import DOCS, _value, money
from saakshya.assistant.way import Step, in_the_way
from saakshya.contracts.ids import parse_ev_id

Result = Literal["GONE", "SAME", "NEW", "UNCHECKED", "NONE"]
State = Literal["GONE", "SAME", "NEW", "UNCHECKED", "DIFFERS"]


class Row(NamedTuple):
    holder: str
    day: date
    party: str
    amount_paise: int
    way: str


class Statement(NamedTuple):
    holder: str
    start: date
    end: date


@dataclass(frozen=True, slots=True)
class Run:
    run_no: int
    review: Mapping[str, Any]
    points: tuple[int, int] | None
    papers: Mapping[str, frozenset[str]]
    """Which files this run read, for each kind of paper: the first six characters of their hash."""
    statements: Sequence[Statement]
    rows: Mapping[str, Row] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Difference:
    state: State
    name: str
    before: str
    now: str


@dataclass(frozen=True, slots=True)
class Changes:
    result: Result
    headline: str
    detail: str
    rows: tuple[Difference, ...]


HEADLINES: Final[Mapping[Result, str]] = {
    "GONE": "The problem is gone.",
    "SAME": "Still the same problem.",
    "NEW": "Something new came up.",
    "UNCHECKED": "This could not be checked again.",
    "NONE": "Nothing important changed.",
}
_GONE: Final[Mapping[str, str]] = {
    "statement": "the row that did not add up is no longer there",
    "circle": "the money circle is no longer there",
    "back": "the payments that came back are no longer there",
}
_STOPS: Final = ("PAPER", "STUCK", "LOAN")
_HALF: Final = "half"
"""The key of "a part of the analysis did not finish" in `way.HALF`."""


def _list(items: Sequence[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def _small(text: str) -> str:
    """For the middle of a sentence: "Row 3 …" becomes "row 3 …", "GST …" and "A row" stay readable."""
    return text[0].lower() + text[1:] if re.match(r"[A-Z](?:[a-z]| )", text) else text


def _papers_said(old: Run, new: Run) -> str:
    changed = [k for k, v in new.papers.items() if v and v != old.papers.get(k, frozenset())]
    names = [f"the {DOCS.get(k, 'paper')}" for k in changed]
    if not names:
        return "No paper was replaced"
    one = len(names) == 1 and not names[0].endswith("statements")
    text = f"{_list(names)} {'was' if one else 'were'} "
    text += "replaced" if all(old.papers.get(k) for k in changed) else "sent"
    return text[0].upper() + text[1:]


def _behind(step: Step, run: Run) -> frozenset[Row]:
    return frozenset(run.rows[e] for e in step.ev_ids if e in run.rows)


def _why_unchecked(step: Step, old: Run, new: Run, now: Mapping[str, Step]) -> str | None:
    """Why the new run says nothing about this problem, or `None` when it was checked again."""
    if _HALF in now:
        return "A part of the analysis did not finish this time."
    refs = {parse_ev_id(e).doc_short.upper() for e in step.ev_ids}
    for kind, files in old.papers.items():
        if files & refs and not new.papers.get(kind):
            return f"The {DOCS.get(kind, 'paper')} is missing now."
    for r in _behind(step, old):
        if not any(s.holder == r.holder and s.start <= r.day <= s.end for s in new.statements):
            return "The new bank statement is about other days or another account."
    return None


def _figures(run: Run) -> dict[str, str]:
    p = run.review["proposal"]
    cover = next((m for m in run.review["metrics"] if m["code"] == "DSCR_PROFORMA" and m["value_text"] is not None), None)  # fmt: skip
    failed = [rule_name(r["rule_id"]) for r in run.review["policy_results"] if r["outcome"] != "PASS"]  # fmt: skip
    waiting = sum(o["status"] == "OPEN" for o in run.review["objections"])
    points = f", {run.points[0]} of {run.points[1]} points" if run.points else ""
    grade = "Not known" if p["risk_grade"] == "INCONCLUSIVE" else p["risk_grade"]
    some = p["amount_paise"] > 0
    return {
        "Grade": f"{grade}{points}",
        "Loan": money(p["amount_paise"]) if some else "None",
        "EMI": money(p["emi_paise"]) if some else "None",
        "Time": f"{p['tenure_months']} months" if some else "None",
        "Cash covers the debts": f"{_value('RATIO', cover['value_text'])} times"
        if cover
        else "Not known",
        "Rules that did not pass": ", ".join(failed) or "None",
        "Open objections": str(waiting) if waiting else "None",
    }


def _paper_rows(old: Run, new: Run) -> list[Difference]:
    out = []
    for kind in dict.fromkeys([*old.papers, *new.papers]):
        a, b = old.papers.get(kind, frozenset()), new.papers.get(kind, frozenset())
        if a != b:
            now = "Not given" if not b else "One more file" if a and a < b else "A new file"
            name = DOCS.get(kind, "paper")
            out.append(Difference("DIFFERS", name[0].upper() + name[1:], "The first file" if a else "Not given", now))  # fmt: skip
    return out


def compare(old: Run, new: Run) -> Changes:
    was = {s.key: s for s in in_the_way(old.review) if s.kind != "NICE"}
    now = {s.key: s for s in in_the_way(new.review) if s.kind != "NICE"}
    stops_was = {k for k, s in was.items() if s.kind in _STOPS}
    stops_now = {k for k, s in now.items() if s.kind in _STOPS}
    main = stops_was or set(
        was
    )  # what the case was about: what blocked it, or else what had to be answered
    fresh = (stops_now or (set() if stops_was else set(now))) - set(was)
    still = [k for k in was if k in main and k in now]
    gone = [k for k in was if k not in now]
    reasons = {k: why for k in gone if (why := _why_unchecked(was[k], old, new, now)) is not None}

    papers, first = _papers_said(old, new), next((now[k].text for k in now if k in fresh), "")
    unchecked = next((reasons[k] for k in gone if k in main and k in reasons), None)
    result: Result
    if still:
        result = "SAME"
        join = "and" if papers.startswith("No ") else "but"
        detail = f"{papers}, {join} {_small(now[still[0]].text)}"
        detail += f" Something new came up too: {first}" if first else ""
    elif fresh:
        result, detail = "NEW", f"{papers}. {first}"
        if main:
            detail += " The old problem could not be checked again." if unchecked else " The old problem is gone."  # fmt: skip
    elif unchecked:
        result = "UNCHECKED"
        detail = f"{unchecked} That is no improvement. Look at it again before you decide."
    elif main:
        result, left = "GONE", next(k for k in gone if k in main)
        detail = f"{papers}, and {_GONE.get(left) or f'this is no longer found: {_small(was[left].text)}'.rstrip('.')}."  # fmt: skip
        if set(now) - set(was):
            detail += " Something smaller is new. See the table."
    else:
        result, detail = "NONE", f"{papers}. Neither run found something that stops this loan."

    rows = _paper_rows(old, new)
    for k in dict.fromkeys([*was, *now]):
        if k not in now:
            text = "Could not be checked this time" if k in reasons else "No longer there"
            rows.append(Difference("UNCHECKED" if k in reasons else "GONE", "What was found", was[k].text, text))  # fmt: skip
        elif k not in was:
            rows.append(Difference("NEW", "What was found", "Not there", now[k].text))
        elif k in main:
            a, b = _behind(was[k], old), _behind(now[k], new)
            other = " Now in other rows." if a and b and a != b else ""
            rows.append(Difference("SAME", "What was found", was[k].text, now[k].text + other))
    after = _figures(new)
    rows += [Difference("DIFFERS", n, v, after[n]) for n, v in _figures(old).items() if v != after[n]]  # fmt: skip
    return Changes(result, HEADLINES[result], detail, tuple(rows))
