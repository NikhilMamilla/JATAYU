"""The facts of one run, in plain words, with their evidence."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_DOWN, Decimal
from typing import Any

from saakshya.agents.cam_writer.words import (
    CONSTRAINTS,
    FINDINGS,
    OBJECTIONS,
    RULES,
    objection_words,
)
from saakshya.contracts.money import format_inr


@dataclass(frozen=True, slots=True)
class Card:
    card_id: str
    topic: str
    text: str
    ev_ids: tuple[str, ...] = ()
    keys: str = ""
    """Extra words a person may use for this fact; searched, never shown."""


DOCS = {
    "BANK_STATEMENT": "bank statement",
    "GST_RETURN_3B": "GST return (GSTR-3B)",
    "GST_RETURN_1": "GST return (GSTR-1)",
    "ITR": "income tax return",
    "FINANCIAL_STATEMENTS": "financial statements",
    "KYC": "KYC record",
    "UDYAM": "Udyam certificate",
    "BUREAU_REPORT": "credit bureau report",
    "LOAN_APPLICATION": "loan application",
}
MANDATORY = (
    "BANK_STATEMENT",
    "FINANCIAL_STATEMENTS",
    "KYC",
    "UDYAM",
    "LOAN_APPLICATION",
    "GST_RETURN_3B",
)
FACTORS = {
    "BUREAU_SCORE_F": ("credit score", "cibil bureau"),
    "DPD30": ("late loan payments in the last year", "delay overdue dpd missed history"),
    "DPD90": (
        "loan payments more than 90 days late in two years",
        "delay overdue dpd default missed history",
    ),
    "UTILISATION_F": ("credit limit in use", "utilisation"),
    "ENQUIRIES_F": ("recent loan enquiries", "enquiry applied"),
    "VINTAGE_F": ("years in business", "age vintage old"),
    "ABB_F": ("average bank balance", "abb"),
    "BOUNCE_F": ("cheque bounces", "bounce returned"),
    "CASH_SHARE_F": ("cash deposits", "cash"),
    "DSCR_F": ("cash against debt", "dscr cover repay"),
    "BANK_GST": ("bank against GST", "gst reconciliation"),
}
METRICS = {
    "AVG_MONTHLY_TURNOVER": (
        "On average, {} came in each month.",
        "monthly income turnover sales inflow earn",
    ),
    "TOTAL_INFLOW": (
        "In total, {} came into the bank account in the period.",
        "total money in credits deposits inflow",
    ),
    "TOTAL_OUTFLOW": (
        "In total, {} went out of the bank account in the period.",
        "total money out debits outflow spent",
    ),
    "TOTAL_INFLOW_ADJ": (
        "Without the money that went in a circle, {} came in.",
        "adjusted real true inflow without circle",
    ),
    "ABB": ("The average bank balance is {}.", "abb balance"),
    "BOUNCE_COUNT": (
        "{} cheques or mandates bounced in the review period.",
        "bounce returned cheque",
    ),
    "MONTHS_COVERED": (
        "The bank statement covers {} months.",
        "period months cover how long statement",
    ),
    "CASH_DEPOSIT_SHARE": ("Cash is {} of the deposits.", "cash deposit share"),
    "DSCR": (
        "Before this loan, the free cash covers the debt {} times.",
        "dscr cover debt repay before",
    ),
    "DSCR_PROFORMA": (
        "After this loan, the free cash covers the debt {} times.",
        "dscr cover debt repay after new",
    ),
    "BANK_TO_GST_RATIO": (
        "Money received in the bank is {} times the sales in the GST return.",
        "gst bank ratio match sales",
    ),
    "INFLOW_CONCENTRATION": (
        "The largest single payer gives {} of the money.",
        "largest payer customer concentration depend buyer",
    ),
    "DEBT_SERVICE_ANNUAL": (
        "The business already pays {} a year for its existing loans.",
        "existing loan debt already running emi",
    ),
    "EMI_OUTFLOW": (
        "Loan instalments already paid from the bank come to {}.",
        "existing loans emi running",
    ),
}


def money(paise: int) -> str:
    return format_inr(int(paise)).removesuffix(".00")


_BP_APART = re.compile(r"(\d+) bp apart, tolerance (\d+) bp \((BANK_ABOVE_GST|BANK_BELOW_GST)\)")
_PERIOD = re.compile(r"\bFY(\d{4})-(\d{2})-Q([1-4])\b")


def plain(text: str) -> str:
    """The agents' short notes in everyday words: basis points become percent, a quarter becomes its months."""
    quarter = {
        "1": "April to June",
        "2": "July to September",
        "3": "October to December",
        "4": "January to March",
    }
    text = _BP_APART.sub(
        lambda m: (
            f"{int(m[1]) / 100:g}% apart, and only {int(m[2]) / 100:g}% is allowed. The bank shows {'more' if 'ABOVE' in m[3] else 'less'} than the GST return"
        ),
        text,
    )
    text = _PERIOD.sub(lambda m: f"{quarter[m[3]]} {m[1] if m[3] != '4' else int(m[1]) + 1}", text)
    return re.sub(r" \(score \d+ bp\)", "", text)


def _value(unit: str, text: str, code: str = "") -> str:
    if unit == "PAISE":
        return money(int(text))
    if unit in ("BPS", "BP"):
        return f"{int(text) / 100:g}%"
    if unit == "RATIO" and code == "INFLOW_CONCENTRATION":
        return f"{float(text) * 100:.0f}%"
    if unit == "RATIO":
        cut = Decimal(text).quantize(
            Decimal("0.01"), rounding=ROUND_DOWN
        )  # as on the case page: never rounded up
        return format(cut.normalize(), "f")
    return text


def _month(m: Mapping[str, Any]) -> str:
    return f"{date.fromisoformat(m['label'] + '-01'):%B %Y} ({money(m['inflow_paise'])})"


def build(
    case: Mapping[str, Any],
    work: Mapping[str, Any],
    review: Mapping[str, Any],
    *,
    papers: Mapping[str, str] | None = None,
    declared: Sequence[tuple[int, str]] = (),
) -> tuple[Card, ...]:
    """`papers`: the start of a file's hash (as in its evidence ids) and its kind. `declared`: the sales of each GST
    return in paise, without the tax, and where they are printed."""
    out: list[Card] = []

    def add(topic: str, text: str, ev: Sequence[str] = (), keys: str = "") -> None:
        out.append(Card(f"F{len(out) + 1}", topic, text, tuple(ev), keys))

    name = case.get("applicant_label") or "The business"
    docs = [d["doc_type"] for d in work.get("documents", [])]
    have = [DOCS[t] for t in dict.fromkeys(docs) if t in DOCS]
    if have:
        add(
            "documents",
            f"{len(docs)} files were given: {', '.join(have)}.",
            keys="which documents papers files uploaded submitted",
        )
    missing = [DOCS[t] for t in MANDATORY if t not in docs]
    add(
        "documents",
        f"Missing mandatory documents: {', '.join(missing)}."
        if missing
        else "All 6 mandatory documents are here.",
        keys="missing pending required mandatory documents complete need",
    )
    if missing and not work.get("risk"):
        add(
            "documents",
            "There is no grade and no loan amount yet, because the agents stopped: a mandatory document is missing.",
            keys="why no grade stopped status agents result",
        )
    if asked := case.get("requested_amount_paise"):
        add(
            "loan",
            f"{name} asked for {money(asked)}.",
            keys="asked requested applied wanted loan amount",
        )
    if declared:
        add(
            "figures",
            f"The GST return declares sales of {money(sum(p for p, _ in declared))}, without the tax.",
            [e for _, e in declared],
            "gst declared sales turnover told reported return",
        )
    if flows := [m for m in work.get("months", []) if m["inflow_paise"]]:
        most, least = (f(flows, key=lambda m: m["inflow_paise"]) for f in (max, min))
        add(
            "figures",
            f"The most money came in in {_month(most)}, and the least in {_month(least)}.",
            keys="month highest lowest best worst sales income",
        )
    proposal, blocking = review.get("proposal"), review.get("blocking") or {}
    status = case.get("status", "")
    if blocking.get("blocked") and blocking.get("open_hard"):
        reasons = [
            p
            for p in review.get("policy_results", [])
            if p["rule_kind"] == "HARD" and p["outcome"] != "PASS"
        ]
        blockers = {
            OBJECTIONS.get(objection_words(o["code"], "HARD"), o["code"])
            for o in review.get("objections", [])
            if o["blocker_class"] == "HARD"
        }
        why = " and ".join(f'"{RULES.get(p["rule_id"], (p["rule_id"],))[0]}"' for p in reasons)
        add(
            "decision",
            f"{name} is blocked. A hard rule did not pass: {why}. No one can approve it; the officer can reject it or send it back."
            if why
            else f"{name} is blocked: {' and '.join(sorted(blockers))}. No one can approve it; the officer can reject it or send it back.",
            [e for p in reasons for e in p["ev_ids"]],
            "why blocked rejected refused cannot approve decision status stopped reason result verdict",
        )
    elif status == "AWAITING_APPROVAL" and blocking.get("blocked"):
        add(
            "decision",
            f"No hard rule stops {name}, but an objection is open. The officer has to answer it before approving.",
            keys="approve approved can decision status result verdict safe eligible blocked why",
        )
    elif status == "AWAITING_APPROVAL":
        add(
            "decision",
            f"Nothing blocks {name}. The officer decides.",
            keys="approve approved can decision status result verdict safe eligible blocked",
        )
    if status in ("APPROVED", "REJECTED", "SENT_BACK"):
        last = case.get("last_decision") or {}
        add(
            "decision",
            f"An officer already decided: {status.replace('_', ' ').lower()}.",
            keys="decision who when " + str(last.get("decided_by_name", "")),
        )
    if not review and not missing:
        add(
            "decision",
            f"The case is in the state {status.replace('_', ' ').lower()}. There is no proposal to decide on yet.",
            keys="status decision approve result",
        )
    elif not review:
        add(
            "decision",
            f"{name} is waiting for documents: {', '.join(missing)}. Nothing can be decided before that.",
            keys="status decision approve result why blocked stopped",
        )
    if proposal and asked and proposal["amount_paise"] < asked and proposal.get("binding_constraint") in CONSTRAINTS:  # fmt: skip
        add(
            "loan",
            f"The proposed loan is {money(proposal['amount_paise'])} and not the {money(asked)} that was asked for. It is limited by {CONSTRAINTS[proposal['binding_constraint']]}.",
            keys="smaller less lower reduced than asked why limited proposed",
        )
    if proposal:
        add(
            "loan",
            f"The loan is {money(proposal['amount_paise'])} over {proposal['tenure_months']} months at {proposal['rate_bp'] / 100:g}% a year. The monthly instalment (EMI) is {money(proposal['emi_paise'])}.",
            keys="loan amount emi instalment installment interest rate tenure months monthly how much",
        )
    risk = work.get("risk") or {}
    if risk:
        add(
            "grade",
            f"The risk grade is {risk['grade']}, with {risk['score_points']} of {risk['max_points']} points.",
            [e for f in risk.get("factors", []) for e in f["ev_ids"]][:12],
            "grade score points risk rating",
        )
        for cap in risk.get("caps", []):
            code = cap.get("cap_code") or cap.get("code") or ""
            add(
                "grade",
                f"The grade is held down to {cap.get('capped_at') or cap.get('cap')} because of an open {'critical' if 'CRIT' in code else 'high'} fraud finding, whatever the points say.",
                cap.get("ev_ids", ()),
                "why grade low e cap capped although points high",
            )
        for f in risk.get("factors", []):
            label, keys = next(
                (v for k, v in FACTORS.items() if f["factor_code"].startswith(k)),
                (f["factor_code"].removesuffix("_F").lower().replace("_", " "), ""),
            )
            if f["factor_code"] == "VINTAGE_F" and (f.get("observed_text") or "").isdigit():
                months = int(f["observed_text"])
                add(
                    "rules",
                    f"The business is {months // 12} years and {months % 12} months old.",
                    f["ev_ids"],
                    "how old age years business vintage since",
                )
            add(
                "grade",
                f"{label[:1].upper() + label[1:]}: {f['points']} of {f['max_points']} points"
                + (
                    f" (value {f['observed_text']})."
                    if f["factor_code"] in ("BUREAU_SCORE_F", "BOUNCE_F", "ENQUIRIES_F")
                    and f.get("observed_text")
                    else "."
                ),
                f["ev_ids"],
                keys + " points score",
            )
    for p in review.get("policy_results", []):
        label = RULES.get(p["rule_id"], (p["rule_id"], ""))[0]
        word = {"PASS": "passed", "FAIL": "did not pass", "UNKNOWN": "could not be checked"}.get(
            p["outcome"], p["outcome"].lower()
        )
        add(
            "rules",
            f'The {p["rule_kind"].lower()} rule "{label}" ({p["rule_id"]}) {word}.',
            p["ev_ids"],
            "rule policy passed failed limit check",
        )
    if rules := review.get("policy_results"):
        good = sum(1 for p in rules if p["outcome"] == "PASS")
        add(
            "rules",
            f"{good} of {len(rules)} policy rules passed.",
            keys="how many rules passed failed policy",
        )
    seen: set[str] = set()
    for m in work.get("metrics", []):
        if (
            m["code"] in METRICS
            and m["status"] in ("OK", "PARTIAL")
            and m["value_text"] is not None
            and m["code"] not in seen
        ):
            seen.add(m["code"])
            sentence, keys = METRICS[m["code"]]
            add(
                "figures",
                sentence.format(_value(m["unit"], m["value_text"], m["code"])),
                m["ev_ids"],
                keys,
            )
    for f in review.get("findings", []):
        if f["agent"] in ("policy",):
            continue
        circle = f.get("money_circle")
        text = plain(f["text"])
        kinds = {DOCS.get((papers or {}).get(e.split(":")[1], "")) for e in f["ev_ids"]} - {None}
        if len(kinds) == 1 and f["agent"] == "intake":
            text += f" It is in the {kinds.pop()}."
        if circle:
            path = " to ".join(q["label"].title() for q in circle["parties"])
            text = f"{money(circle['amount_paise'])} went in a circle: {path}, and back to {circle['parties'][0]['label'].title()} in {circle['elapsed_days']} days. It is the applicant's own money going round, not a sale."
        add(
            "fraud",
            f"{f['severity'].capitalize()} finding by the {f['agent'].replace('_', ' ')} agent: {text}",
            f["ev_ids"],
            "fraud finding suspicious problem flag cheat circular " + FINDINGS.get(f["code"], ""),
        )
    if (
        not any(
            f["severity"] in ("CRITICAL", "HIGH")
            for f in review.get("findings", [])
            if f["agent"] == "fraud"
        )
        and review.get("findings") is not None
        and work.get("run_no")
    ):
        add(
            "fraud",
            "The fraud checks found nothing serious in this case.",
            keys="fraud any suspicious circular cheating flag clean",
        )
    groups: dict[str, list[Mapping[str, Any]]] = {}
    for o in review.get("objections", []):
        groups.setdefault(objection_words(o["code"], o["blocker_class"]), []).append(o)
    for code, items in groups.items():
        hard = items[0]["blocker_class"] == "HARD"
        add(
            "objections",
            f"{len(items)} objection{'s' if len(items) > 1 else ''}: {OBJECTIONS.get(code, code)}. "
            + ("It cannot be answered away." if hard else "The officer has to answer it."),
            items[0]["ev_ids"],
            "objection challenger against concern answer",
        )
    if review.get("objections") == [] and review.get("run_no"):
        add(
            "objections",
            "The Challenger agent looked for a reason to refuse this loan and found none.",
            keys="objection challenger concern against",
        )
    for s in (review.get("cam") or {}).get("sentences", []):
        if s["section"] in ("missing", "missing_information"):
            add("missing", s["text"], s["ev_ids"], "missing unknown not checked could not limit")
    if review and not any(c.topic == "missing" for c in out):
        add(
            "missing",
            "The memo lists nothing as missing or not available.",
            keys="missing unknown not checked could not limit available",
        )
    return tuple(out)
