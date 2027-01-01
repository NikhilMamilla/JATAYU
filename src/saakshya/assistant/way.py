"""What would make this a yes? For the officer only: what stands in the way, who can settle it, and what moved the grade.

Fixed sentences from the stored results of one case. The grade is worked out by the real `score()`, with one cap or one
fact changed; the largest loan by the same sum as the slider. Nothing is stored, sent or decided. It must never reach a
customer: it would teach a cheat what to change. A test holds it against the letter.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import ROUND_FLOOR, Decimal
from typing import Any, Final, Literal

from saakshya.agents.cam_writer.words import CONSTRAINTS, rule_name, rule_values
from saakshya.assistant.cards import DOCS, MANDATORY, money
from saakshya.assistant.tools import plan
from saakshya.contracts.ids import parse_ev_id
from saakshya.kernel.scoring import Fact, LoadedScorecard, ScoreResult, score

Kind = Literal["PAPER", "STUCK", "ANSWER", "LOAN", "NICE"]
Who = Literal["you", "customer"]
Verdict = Literal["CLEAR", "ANSWERS", "LOAN", "PAPERS", "STUCK", "WAIT"]
ORDER: Final[tuple[Kind, ...]] = ("PAPER", "STUCK", "ANSWER", "LOAN", "NICE")
AGAIN: Final = "Then run the analysis again."


@dataclass(frozen=True, slots=True)
class Step:
    kind: Kind
    text: str
    todo: str
    who: Who
    ev_ids: tuple[str, ...] = ()
    key: str = ""
    """The topic: the same problem has the same key in every run."""


@dataclass(frozen=True, slots=True)
class Way:
    verdict: Verdict
    headline: str
    steps: tuple[Step, ...]
    then: str | None
    moved: tuple[str, ...]
    """What moved the grade. A calculation, not a promise."""


@dataclass(frozen=True, slots=True)
class Topic:
    """One thing that stands in the way. `paper`: a new paper can settle it, even when nobody can answer it away."""

    key: str
    text: str
    todo: str = ""
    paper: bool = False
    loan: bool = False
    you: bool = False  # the officer settles it, although it is a "paper" thing


GENERAL: Final = 'The check "{}" did not pass.'
_LOOK: Final = "Read it in the case and ask your team lead."
IDENTITY: Final = Topic("identity", "One of the papers is in another name or PAN.", "Ask for the same paper in the name and PAN of the business.", paper=True)  # fmt: skip
UDYAM: Final = Topic("udyam", "The Udyam registration does not match the business.", "Ask for the current Udyam certificate, downloaded from the Udyam portal.", paper=True)  # fmt: skip
SCAN: Final = Topic("scan", "One file holds something that a reader can't see.", "Open the file, read what is hidden, and ask for a fresh copy from where it was issued.", paper=True)  # fmt: skip
GST_GAP: Final = Topic("gst-gap", "The bank and the GST return show different sales.", "Ask for the sales register and a sheet that explains the gap.")  # fmt: skip
GST_MISSING: Final = Topic("gst-missing", "A GST return is missing.", "Ask for it, or say why the loan can go on without it.")  # fmt: skip
STALE: Final = Topic("stale", "The credit report is too old.", "Ask for a new credit report.")
STATEMENT: Final = Topic("statement", "{row} does not add up.", "Ask for a fresh statement straight from the bank.", paper=True)  # fmt: skip
HALF: Final = Topic(
    "half", "A part of the analysis is missing.", "Run the analysis again.", paper=True, you=True
)
FIGURE: Final = Topic("figure", "A figure that is needed could not be worked out.", "Ask for the financial statements and the bank statement again.", paper=True)  # fmt: skip
MONTHS: Final = Topic("months", "The bank statement covers only a part of the year.", "Ask for the missing months, or say why these are enough.")  # fmt: skip
DISAGREE: Final = Topic("records", "Two papers show different figures.", "Ask which one is right.")
FRAUD: Final = Topic(
    "fraud", "The fraud checks found something critical.", "Ask for papers about it."
)

RULES: Final[Mapping[str, Topic]] = {
    "POL-AMT-001": Topic("amount", "The loan is {found}. The rules allow {needed}.", "Propose a smaller loan.", loan=True),
    "POL-TEN-001": Topic("tenure", "The time is {found}. The rules allow {needed}.", "Propose a shorter time.", loan=True),
    "POL-DSCR-001": Topic("cover", "The cash covers the debts only {found} times. {needed} is needed.", "Try a smaller loan or a longer time with the sliders.", loan=True),
    "POL-BNC-001": Topic("bounces", "{found} cheques or mandates came back unpaid. {needed} is allowed.", "Wait for months without a returned payment."),
    "POL-KYC-001": IDENTITY,
    "POL-UDY-001": UDYAM,
    "POL-SEC-001": Topic("sector", "This lender gives no loans to this kind of business."),
    "POL-RSK-001": Topic("nograde", "There is no risk grade, because too much is not known.", "Ask for the missing papers.", paper=True),
    "POL-FRD-001": FRAUD,
    "POL-VIN-001": Topic("age", "The business is {found} old. The rules ask for {needed}.", "Ask again when it is old enough."),
    "POL-BUR-001": Topic("score", "The credit score is {found}. The rules ask for {needed}.", "Ask which loan was paid late, and whether it is settled."),
    "POL-BUR-002": STALE,
    "POL-REC-001": GST_GAP,
    "POL-CSH-001": Topic("cash", "{found} of the deposits are cash. The rules ask for {needed}.", "Ask who pays in cash, and why."),
    "POL-CON-001": Topic("buyer", "One buyer brings {found} of the money. The rules ask for {needed}.", "Ask what happens if this buyer stops."),
}  # fmt: skip
"""What a rule that did not hold means, and what would settle it."""

FINDINGS: Final[Mapping[str, Topic]] = {
    "CIRCULAR_TRADING": Topic("circle", "The money went in a circle.", "Ask for invoices from the companies."),
    "ROUND_TRIPPING": Topic("back", "Money was paid to a party and came back.", "Ask what was bought or sold, and for the invoices."),
    "GST_BANK_MISMATCH": GST_GAP,
    "WINDOW_DRESSING": Topic("month-end", "Much money came in at the end of a month and left again.", "Ask for papers about these deposits."),
    "RELATED_PARTY": Topic("related", "A large part of the trade is with a company of the owner or the family.", "Ask for a list of these companies."),
    "KYC_IDENTITY_MISMATCH": IDENTITY,
    "KYC_IDENTITY_POSSIBLE": Topic("name", "A name in the papers is nearly the same, but not quite.", "Look at both names and say whether it is one person."),
    "UDYAM_INVALID": UDYAM,
    "BALANCE_BREAK": STATEMENT,
    "TAMPER_METADATA": Topic("changed-file", "One file looks changed after it was made.", "Ask for a fresh copy from where it was issued.", paper=True),
    "HIDDEN_TEXT": SCAN,
    "ACTIVE_CONTENT": SCAN,
    "INJECTION_PHRASE": SCAN,
    "MISSING_FILING": GST_MISSING,
    "PERIOD_GAP": GST_MISSING,
    "ITR_MISMATCH": DISAGREE,
    "FS_MISMATCH": DISAGREE,
    "GST_1_3B_MISMATCH": DISAGREE,
    "BUREAU_STALE": STALE,
}  # fmt: skip

OBJECTIONS: Final[Mapping[str, Topic]] = {
    "CHK_POLICY_HARD": FRAUD,  # read from the rule itself, below
    "CHK_CRITICAL_FINDING": FRAUD,  # read from the finding itself, below
    "CHK_CONTRADICTION": DISAGREE,
    "CHK_AGENT_FAILED": HALF,
    "AGENT_FAILED": HALF,
    "CHK_AGENT_INCONCLUSIVE": FIGURE,
    "CHK_GST_MISSING": GST_MISSING,
    "CHK_MISSING_MONTHS": MONTHS,
    "CHK_STALE_BUREAU": STALE,
    "CHK_NEAR_LIMIT": Topic("near", "{name}: {found}. The limit is {needed}, so it only just passes.", "Say why that is enough, or propose a smaller loan."),
    "CHK_BINDING_NOT_REQUESTED": Topic("binding", "The loan is smaller than what was asked for. It is held by {why}.", "Ask whether the smaller loan still helps.", loan=True),
    "CHK_FALLBACK_USED": Topic("backup", "One step used its backup method.", "Read its result and say that it is fine."),
    "CHK_CAM_INSUFFICIENT_EVIDENCE": Topic("memo", "Many sentences of the memo had no source and were taken out.", "Read the memo and say why you can still decide."),
    "CHK_SCAN_SIGNAL": SCAN,
}  # fmt: skip

_CAPS: Final[Mapping[str, tuple[str, str, int]]] = {
    "CAP_KYC_MISMATCH": ("a paper in another name or PAN", "KYC_MATCH", 0),
    "CAP_CRITICAL_FRAUD": ("a critical fraud finding", "FRAUD_CRITICAL_COUNT", 1),
    "CAP_HIGH_FRAUD": ("a serious fraud finding", "FRAUD_HIGH_COUNT", 1),
}
"""Cap -> its words, the fact behind it, and the value of that fact when the cap holds."""
_FACTORS: Final[Mapping[str, tuple[str, str]]] = {
    "BUREAU_SCORE_F": ("Credit score", ""),
    "DPD30_12M_F": ("Late payments in the last year", ""),
    "DPD90_24M_F": ("Long delays in two years", ""),
    "UTILISATION_F": ("Credit limit in use", "share"),
    "ENQUIRIES_F": ("Recent loan enquiries", ""),
    "VINTAGE_F": ("Years in business", "months"),
    "ABB_F": ("Average bank balance", "money"),
    "BOUNCE_F": ("Returned payments", ""),
    "CASH_SHARE_F": ("Cash deposits", "share"),
    "DSCR_F": ("Cash against debt", "ratio"),
    "BANK_GST_F": ("Bank against GST", "ratio"),
    "MONTHS_COVERED_F": ("Months of bank rows", "months"),
}


def cap_words(code: str) -> str:
    return _CAPS[code][0] if code in _CAPS else "a rule of the score card"


_CODE = re.compile(r"\b[A-Z][A-Z0-9_]{5,}\b|\bPOL-[A-Z]+-\d+\b")


# ---- what stands in the way


def _a_row(ev_ids: Sequence[str]) -> str:
    try:
        ref = parse_ev_id(ev_ids[0])
    except (IndexError, ValueError):
        return "A row of the bank statement"
    return f"Row {ref.row} on page {ref.page} of the bank statement"


def _step(topic: Topic, *, hard: bool, nice: bool, by_customer: bool, ev: Sequence[str]) -> Step:
    ask = topic.todo
    if topic.loan:
        return Step("LOAN", topic.text, ask, "you", tuple(ev))
    if nice:
        return Step("NICE", topic.text, ask, "customer" if by_customer else "you", tuple(ev))
    if not hard:
        return Step("ANSWER", topic.text, ask, "customer" if by_customer else "you", tuple(ev))
    if topic.paper:
        todo = ask if topic.you else f"{ask} {AGAIN}"
        return Step("PAPER", topic.text, todo, "you" if topic.you else "customer", tuple(ev))
    end = f", or send it back and {ask[0].lower()}{ask[1:]}" if ask else "."
    return Step("STUCK", topic.text, ask if ask == _LOOK else f"Reject the case{end}", "you", tuple(ev))  # fmt: skip


def _values(r: Mapping[str, Any]) -> tuple[str, str]:
    """Found and needed, with two digits at most. Rounded down, as everywhere."""
    found, needed = rule_values(r["rule_id"], r["observed_text"], r["threshold_text"])
    return re.sub(r"(\d\.\d\d)\d+", r"\1", found), needed


def _rule_topic(r: Mapping[str, Any], critical: Sequence[Mapping[str, Any]]) -> Topic:
    rule_id = r["rule_id"]
    if rule_id == "POL-FRD-001" and r["outcome"] != "UNKNOWN":
        return next((FINDINGS[f["code"]] for f in critical if f["code"] in FINDINGS), FRAUD)
    known = RULES.get(rule_id)
    if known is None:
        return Topic(rule_id, GENERAL.format(rule_id), _LOOK)
    if r["outcome"] == "UNKNOWN" and rule_id == "POL-BNC-001":
        # not "failed": nobody counted 6 full months, so the returned cheques could not be checked
        name = rule_name(rule_id)
        return Topic("bounces-unknown", f'The rule "{name}" could not be checked, because the bank statements do not cover 6 full months.', "Ask for the bank statements of the last 6 months, with no month missing.", paper=True)  # fmt: skip
    if r["outcome"] == "UNKNOWN":
        name = rule_name(rule_id)
        return Topic(f"unknown-{rule_id}", f'The rule "{name}" could not be checked, because a figure is missing.', "Ask for the paper that shows it.", paper=True)  # fmt: skip
    found, needed = _values(r)
    return replace(known, text=known.text.format(found=found, needed=needed))


def _objection_topic(o: Mapping[str, Any], review: Mapping[str, Any]) -> Topic:
    code = o["code"]
    if code == "CHK_CONTRADICTION" and o["blocker_class"] == "HARD":
        return STATEMENT
    if code in ("CHK_CONTRADICTION", "CHK_CRITICAL_FINDING"):
        named = (FINDINGS[c] for c in _CODE.findall(o["text"]) if c in FINDINGS)
        return next(named, OBJECTIONS[code])
    topic = OBJECTIONS.get(code)
    if topic is None:
        return Topic(code, GENERAL.format(code), _LOOK)
    if code == "CHK_NEAR_LIMIT":
        rules = {r["rule_id"]: r for r in review["policy_results"]}
        r = next((rules[c] for c in _CODE.findall(o["text"]) if c in rules), None)
        if r is None:
            return Topic("near", "A rule only just passes.", topic.todo)
        found, needed = _values(r)
        text = topic.text.format(name=rule_name(r["rule_id"]), found=found, needed=needed)
        return replace(topic, key=f"near-{r['rule_id']}", text=text)
    if code == "CHK_BINDING_NOT_REQUESTED":
        held = review["proposal"]["binding_constraint"]
        return replace(topic, text=topic.text.format(why=CONSTRAINTS.get(held, held)))
    return topic


def in_the_way(review: Mapping[str, Any]) -> tuple[Step, ...]:
    found: dict[str, Step] = {}

    def add(topic: Topic, ev: Sequence[str], *, hard: bool = False, nice: bool = False, by_customer: bool = False) -> None:  # fmt: skip
        if "{row}" in topic.text:
            topic = replace(topic, text=topic.text.format(row=_a_row(ev)))
        new = replace(_step(topic, hard=hard, nice=nice, by_customer=by_customer, ev=ev), key=topic.key)  # fmt: skip
        old = found.get(topic.key)
        if old is None or ORDER.index(new.kind) < ORDER.index(old.kind):
            found[topic.key] = new

    serious = [f for f in review["findings"] if f["severity"] in ("HIGH", "CRITICAL") and f["agent"] != "policy"]  # fmt: skip
    critical = [f for f in serious if f["severity"] == "CRITICAL"]
    for r in review["policy_results"]:
        if r["outcome"] != "PASS":
            hard = r["rule_kind"] == "HARD"
            add(_rule_topic(r, critical), r["ev_ids"], hard=hard, nice=not hard, by_customer=not hard)  # fmt: skip
    for o in review["objections"]:
        if o["status"] == "OPEN" and o["code"] != "CHK_POLICY_HARD":  # the rule itself says more
            add(_objection_topic(o, review), o["ev_ids"], hard=o["blocker_class"] == "HARD")
    for f in serious:
        if f["code"] in FINDINGS:
            add(FINDINGS[f["code"]], f["ev_ids"], by_customer=True)
    return tuple(sorted(found.values(), key=lambda s: ORDER.index(s.kind)))


# ---- the grade, worked out again


def _facts(risk: Mapping[str, Any], card: LoadedScorecard) -> dict[str, Fact]:
    """The facts behind a stored grade, read back from its factors and caps."""
    sheet = card.scorecard
    ours = {f["factor_code"]: f for f in risk["factors"]}
    thin = any(code.startswith("TF_") for code in ours)
    facts: dict[str, Fact] = {}
    if not thin:
        facts["BUREAU_HISTORY_MONTHS"] = Fact(sheet.thin_file_min_history_months)
    for factor in (sheet.thin_file if thin else sheet.standard).factors:
        stored = ours.get(factor.id)
        if stored and stored["status"] == "OK" and stored["observed_text"]:
            text = stored["observed_text"]
            facts[factor.fact] = Fact(Decimal(text) if "." in text else int(text))
    held = {c["cap_code"] for c in risk["caps"]}
    for cap, (_, fact, value) in _CAPS.items():
        facts[fact] = Fact(value if cap in held else 1 - value)
    return facts


def _without(facts: Mapping[str, Fact], caps: Collection[str]) -> dict[str, Fact]:
    return {**facts, **{_CAPS[c][1]: Fact(1 - _CAPS[c][2]) for c in caps if c in _CAPS}}


def _points(r: ScoreResult) -> str:
    return f"{r.grade}, {r.score_points} of {r.max_points} points"


def _shown(text: str, unit: str) -> str:
    if unit == "money":
        return money(int(text))
    if unit == "share":
        return f"{Decimal(text) / 100:f}%"
    if unit == "months":
        return f"{text} months"
    if unit == "ratio":
        return str(Decimal(text).quantize(Decimal("0.01"), rounding=ROUND_FLOOR))
    return text


def _sentence(words: str) -> str:
    return words[:1].upper() + words[1:]


def _moved(risk: Mapping[str, Any], card: LoadedScorecard) -> tuple[str, ...]:
    facts = _facts(risk, card)
    now = score(card, facts)
    sure = (now.grade, now.score_points) == (risk["grade"], risk["score_points"])
    if risk["grade"] == "INCONCLUSIVE":
        return ("There is no grade, because too much is not known.",)
    lines = []
    caps = [c for c in risk["caps"] if c["cap_code"] in _CAPS]
    for c in caps:
        line = f"{_sentence(_CAPS[c['cap_code']][0])} caps the grade at {c['capped_at']}."
        if sure:
            other = score(card, _without(facts, [c["cap_code"]]))
            left = [x["cap_code"] for x in caps if x is not c]
            if not left:
                line += f" Without it: {_points(other)}."
            else:
                still = "still " if other.grade == now.grade else ""
                holds = next((x.cap_code for x in other.caps if x.capped_at == other.grade), left[0])  # fmt: skip
                line += (
                    f" Without it: {still}{other.grade}, because {_CAPS[holds][0]} still holds it."
                )
        lines.append(line)
    if len(caps) > 1 and sure:
        both = "both" if len(caps) == 2 else "all of them"
        lines.append(f"Without {both}: {_points(score(card, _without(facts, [c['cap_code'] for c in caps])))}.")  # fmt: skip
    if any(c["cap_code"] == "CAP_THIN_FILE" for c in risk["caps"]):
        lines.append("The credit history is short, so B is the best grade that is possible.")
    for f in risk["factors"]:
        name, unit = _FACTORS.get(f["factor_code"].removeprefix("TF_"), (f["factor_code"], ""))
        if f["status"] == "MISSING":
            lines.append(f"{name}: not known, so it brings no points (up to {f['max_points']}). That does not mean it is bad.")  # fmt: skip
        elif f["points"] < f["max_points"]:
            lines.append(f"{name} ({_shown(f['observed_text'], unit)}): {f['points']} of {f['max_points']} points.")  # fmt: skip
    if not lines:
        lines.append(f"Nothing was taken off: {risk['score_points']} of {risk['max_points']} points.")  # fmt: skip
    return tuple(lines)


# ---- and then


def _then(
    case: Mapping[str, Any], review: Mapping[str, Any], risk: Mapping[str, Any] | None,
    card: LoadedScorecard, numbers: Mapping[str, Any], steps: Sequence[Step],
) -> str:  # fmt: skip
    """The grade and the loan once the papers are settled and nothing else has changed."""
    papers = {s.text for s in steps if s.kind == "PAPER"}
    lifted = ["CAP_KYC_MISMATCH"] if IDENTITY.text in papers else []
    grade = "INCONCLUSIVE"
    if risk is not None and risk["grade"] != "INCONCLUSIVE":
        grade = score(card, _without(_facts(risk, card), lifted)).grade if lifted else risk["grade"]
    if grade == "INCONCLUSIVE":
        return "the analysis can give a grade."
    asked = case.get("requested_amount_paise") or review["proposal"]["amount_paise"]
    again = {**review, "proposal": {**review["proposal"], "risk_grade": grade}}
    sums = plan(again, asked, review["proposal"]["tenure_months"] or 36, **numbers) if asked else None  # fmt: skip
    if sums is None:
        return f"the grade is {grade}. How much fits is not known, because the yearly cash is not known."
    fits = min(sums.largest_paise, numbers["cap_paise"])
    if fits >= asked:
        return f"the grade is {grade} and the full {money(asked)} fits."
    return (
        f"the grade is {grade} and {money(fits)} fits, not the {money(asked)} that was asked for."
    )


_HEADLINES: Final[Mapping[Verdict, str]] = {
    "CLEAR": "Nothing stands in the way. You decide.",
    "ANSWERS": "It needs answers first. Then you decide.",
    "LOAN": "Another amount or time could fit. You decide.",
    "PAPERS": "Something must be settled first.",
    "STUCK": "This cannot be settled with a paper alone.",
    "WAIT": "The analysis is still running.",
}


SOURCE: Final[Mapping[str, str]] = {"BANK_STATEMENT": "the PDF from the bank"}
"""Where a copy that can be read comes from, when the paper is a bank statement."""


def _before(status: str, papers: Collection[str], unread: Collection[str] = ()) -> Way:
    """No finished analysis yet. `unread`: kinds of papers that were sent but none of which could be read."""
    if status in ("QUEUED", "RUNNING"):
        return Way("WAIT", _HEADLINES["WAIT"], (), None, ())
    if status in ("AGENT_FAILED", "INTERRUPTED"):
        steps = [Step("PAPER", "The analysis stopped before it was finished.", "Start it again.", "you")]  # fmt: skip
    else:
        steps = [Step("PAPER", f"The {DOCS[d]} is missing.", "Ask for it and upload it.", "customer") for d in MANDATORY if d not in papers]  # fmt: skip
        steps += [Step("PAPER", f"The {DOCS[d]} was sent but could not be read.", f"Ask for a copy that can be read, {SOURCE.get(d, 'the original PDF')}, and upload it.", "customer") for d in MANDATORY if d in papers and d in unread]  # fmt: skip
        steps = steps or [Step("PAPER", "All papers are here.", "Start the analysis.", "you")]
    return Way("PAPERS", _HEADLINES["PAPERS"], tuple(steps), "Then the analysis can start.", ())


def way_to_yes(
    case: Mapping[str, Any], papers: Collection[str], review: Mapping[str, Any] | None,
    risk: Mapping[str, Any] | None, card: LoadedScorecard, numbers: Mapping[str, Any],
    unread: Collection[str] = (),
) -> Way:  # fmt: skip
    """`papers`: the kinds of documents the case holds. `numbers`: the limits of the policy (`policy_numbers`).
    `unread`: the kinds of which every paper sent could not be read; before a finished analysis each is asked for
    again, never counted as here."""
    if review is None:
        return _before(case["status"], papers, unread)
    steps = in_the_way(review)
    if doubled := review.get("two_papers"):  # no paper can help this case, so no step asks for one
        start = Step("STUCK", doubled, "Start a new case.", "you")
        steps = (start, *(s for s in steps if s.kind != "PAPER"))
    kinds = {s.kind for s in steps}
    verdict: Verdict = (
        "STUCK" if "STUCK" in kinds
        else "PAPERS" if "PAPER" in kinds
        else "LOAN" if "LOAN" in kinds
        else "ANSWERS" if "ANSWER" in kinds
        else "CLEAR"
    )  # fmt: skip
    then = None
    if verdict != "STUCK":
        end = _then(case, review, risk, card, numbers, steps)
        if verdict == "PAPERS":
            then = f"Then, if the new papers show the same figures: {end}"
        else:
            then = _sentence(end)
    return Way(verdict, _HEADLINES[verdict], steps, then, _moved(risk, card) if risk else ())
