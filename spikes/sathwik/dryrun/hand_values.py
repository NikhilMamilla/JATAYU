"""Scenario dry run, the INDEPENDENT side: hand values from the generated JSON files.

Owner: Sathwik. Spike code (never imported by src/). All data is synthetic.

This file does not import ``saakshya`` at all: it reads the raw JSON dicts the generator wrote
and recomputes every value with plain Python (dates, ints, ``Fraction``), using the DESIGN
definitions in finance_design.md, not the kernel code:
- applicant metrics use APPLICANT statements only (design table row 50);
- ABB: daily closing balance (last row of the day, else carried), average, half-up (2.13);
- coverage: a month is full when the statements cover its first and last day (2.1);
- credit classes: BUSINESS unless own transfer or an exclusion keyword is in the narration (2.7);
- cash share: CASH channel or a CASH word, over business credits, in bp (2.9);
- bounces: a return word in any narration; last 6 full months (2.10);
- DSCR: (PAT + dep + finance cost) / (finance cost + current maturities), 4 dp half-even (2.4);
- DSCR_PROFORMA: the proposed loan's first-year service from the CLOSED-FORM balance after 12
  payments (the kernel walks the schedule month by month instead), both totals rounded up.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path
from typing import Any

ASSUMED_RATE_BPS = 1200  # ASSUMPTION: no rate in the loan application; 12.00 % a year
LOOKBACK_MONTHS = 6
EXCLUSION_WORDS = {"REV", "REVERSAL", "REFUND", "LOAN", "DISBURSAL", "INT", "INTEREST"}
RETURN_WORDS = {"BOUNCE", "BOUNCED", "RTN", "RET", "RETURN", "RETURNED", "DISHONOURED"}

Row = dict[str, Any]


def load_case(case_dir: Path) -> dict[str, list[dict[str, Any]]]:
    """Every document's ``model`` dict, grouped by the generator's doc id suffix."""
    out: dict[str, list[dict[str, Any]]] = {"BANK": [], "FS": [], "LOANAPP": []}
    for path in sorted(case_dir.glob("*-DOC-*.json")):
        family = path.stem.split("-DOC-")[1].split("-")[0]
        if family in out:
            out[family].append(json.loads(path.read_text(encoding="utf-8"))["model"])
    return out


def _d(text: str) -> date:
    return date.fromisoformat(text)


def _months(start: date, end: date) -> list[tuple[date, date]]:
    months = []
    first = date(start.year, start.month, 1)
    while first <= end:
        nxt = date(first.year + first.month // 12, first.month % 12 + 1, 1)
        months.append((first, nxt - timedelta(days=1)))
        first = nxt
    return months


def abb(stmt: dict[str, Any]) -> tuple[int, int]:
    """(ABB, days) for one statement: last balance of each day, carried over empty days."""
    closing: dict[date, int] = {}
    for row in stmt["transactions"]:
        closing[_d(row["txn_date"])] = row["balance_after_paise"]  # rows are in seq order
    day, end = _d(stmt["period_start"]), _d(stmt["period_end"])
    running, total, days = stmt["opening_balance_paise"], 0, 0
    while day <= end:
        running = closing.get(day, running)
        total, days, day = total + running, days + 1, day + timedelta(days=1)
    return (2 * total + days) // (2 * days), days  # half-up for a positive total


def is_business(row: Row, applicant: str) -> bool:
    words = set(" ".join(row["narration"].split()).upper().split())
    return row["party_key"] != applicant and not words & EXCLUSION_WORDS


def dscr(pat: int, dep: int, fin: int, principal: int) -> str:
    value = Fraction(pat + dep + fin, fin + principal)
    scaled = round(value * 10_000)  # Fraction.__round__ is exact half-even
    sign = "-" if scaled < 0 else ""
    whole, frac = divmod(abs(scaled), 10_000)
    return f"{sign}{whole}.{frac:04d}"


def _ceil(value: Fraction) -> int:
    return -(-value.numerator // value.denominator)


def first_year_service(principal: int, rate_bps: int, tenure: int) -> tuple[int, int, int]:
    """(EMI, first-year interest, first-year principal) from the closed form."""
    n = min(12, tenure)
    if rate_bps == 0:  # no interest: equal instalments, the closed form below divides by r
        emi = _ceil(Fraction(principal, tenure))
        return emi, 0, min(n * emi, principal)
    r = Fraction(rate_bps, 120_000)
    growth = (1 + r) ** tenure
    emi = _ceil(principal * r * growth / (growth - 1))
    g_n = (1 + r) ** n
    balance_after = principal * g_n - emi * (g_n - 1) / r
    principal_paid = principal - balance_after
    interest_paid = n * emi - principal_paid
    return emi, _ceil(interest_paid), _ceil(principal_paid)


def hand_values(case_dir: Path) -> dict[str, str]:
    docs = load_case(case_dir)
    stmts = docs["BANK"]
    out: dict[str, str] = {}
    all_rows = [r for s in stmts for r in s["transactions"]]
    out["case: statements / rows"] = f"{len(stmts)} / {len(all_rows)}"
    ev_ids = [r["ev_id"] for r in all_rows]
    out["case: ev ids unique across case"] = str(len(set(ev_ids)) == len(ev_ids))
    accounts = [s["account_no_hash"] for s in stmts]
    out["dedupe: rows dropped"] = "0" if len(set(accounts)) == len(accounts) else "?"

    applicant = [s for s in stmts if s["holder_role"] == "APPLICANT"]
    assert len(applicant) == 1, "hand script handles one applicant statement"
    stmt = applicant[0]
    key = stmt["account_holder_key"]
    rows = stmt["transactions"]
    start, end = _d(stmt["period_start"]), _d(stmt["period_end"])
    months = _months(start, end)
    full = [m for m in months if start <= m[0] and m[1] <= end]
    out["applicant rows"] = str(len(rows))
    out["MONTHS_COVERED (full / partial / gap)"] = f"{len(full)} / {len(months) - len(full)} / 0"

    value, days = abb(stmt)
    out["ABB paise (days, status)"] = f"{value} ({days}, OK)"

    credits = [r for r in rows if r["direction"] == "CR"]
    business = [r for r in credits if is_business(r, key)]
    out["credits: business / excluded"] = f"{len(business)} / {len(credits) - len(business)}"
    for label, pick in (
        ("RANGE inflow paise", credits),
        ("RANGE outflow paise", [r for r in rows if r["direction"] == "DR"]),
        ("RANGE turnover paise", business),
    ):
        out[label] = str(sum(r["amount_paise"] for r in pick))
    monthly = [
        sum(r["amount_paise"] for r in business if m[0] <= _d(r["txn_date"]) <= m[1])
        for m in months
    ]
    out["monthly turnover paise"] = ";".join(map(str, monthly))
    cash = [r for r in business if r["channel"] == "CASH" or "CASH" in r["narration"].upper()]
    total_business = sum(r["amount_paise"] for r in business)
    out["CASH_DEPOSIT_SHARE bp"] = str(
        sum(r["amount_paise"] for r in cash) * 10_000 // total_business
    )

    returns = [r for r in rows if set(r["narration"].upper().split()) & RETURN_WORDS]
    used = min(LOOKBACK_MONTHS, len(full))
    status = "OK" if used == LOOKBACK_MONTHS else "PARTIAL"
    out["BOUNCE_COUNT (months used, status)"] = f"{len(returns)} ({used}, {status})"

    norm_diff = sum(
        1 for r in all_rows if r["narration_norm"] != " ".join(r["narration"].split()).upper()
    )
    out["rows whose narration_norm differs from the normalised narration"] = str(norm_diff)

    if docs["FS"] and docs["LOANAPP"]:
        fs, app = docs["FS"][0], docs["LOANAPP"][0]
        pat, dep, fin = (
            fs["profit_after_tax_paise"],
            fs["depreciation_paise"],
            fs["finance_cost_paise"],
        )
        cm = fs["current_maturities_ltd_paise"]
        out["DSCR (FY)"] = dscr(pat, dep, fin, cm)
        emi, interest, principal = first_year_service(
            app["requested_amount_paise"], ASSUMED_RATE_BPS, app["tenure_months"]
        )
        out["proposed loan EMI paise (ASSUMED rate)"] = str(emi)
        out["proposed loan year-1 interest / principal paise"] = f"{interest} / {principal}"
        out["DSCR_PROFORMA (FY, ASSUMED rate)"] = dscr(
            pat - interest, dep, fin + interest, cm + principal
        )
        _, _, principal0 = first_year_service(
            app["requested_amount_paise"], 0, app["tenure_months"]
        )
        out["DSCR_PROFORMA (FY, rate 0 %: lowest possible debt service)"] = dscr(
            pat, dep, fin, cm + principal0
        )
    else:
        out["DSCR (FY)"] = "n/a: no FinancialStatements / LoanApplication in case"
    return out


def case_level_checks(case_dir: Path) -> dict[str, str]:
    """Expected answers to the negative checks: a repeated statement id is a programmer error
    (design section 5, fail closed); the same statement as a second document drops every row
    of the copy (design section 4) and leaves ABB unchanged."""
    stmt = next(s for s in load_case(case_dir)["BANK"] if s["holder_role"] == "APPLICANT")
    return {
        "same statement loaded twice (same id)": "rejected",
        "applicant statement uploaded twice (new doc): rows dropped, ABB": (
            f"{len(stmt['transactions'])}, {abb(stmt)[0]}"
        ),
    }


if __name__ == "__main__":
    import sys

    for case in sorted(
        Path(sys.argv[1] if len(sys.argv) > 1 else "data/scenario_dryrun").iterdir()
    ):
        print(case.name, json.dumps(hand_values(case) | case_level_checks(case), indent=2))
