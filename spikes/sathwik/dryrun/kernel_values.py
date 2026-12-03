"""Scenario dry run, the KERNEL side: load each generated bank statement into the contract
``BankStatement`` and run the pure kernel on it, in the order the Cash-Flow agent will.

Owner: Sathwik. Spike code (never imported by src/). All data is synthetic.

Nothing here hard-codes an ev id, a page or a row number: ids are read from the generated rows,
and the "uploaded twice" copy re-derives its ids with ``make_ev_id`` from each row's parsed
page and row, so the script keeps working when kind-T rows move from page 0 to page 1+.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from saakshya.contracts.formulas import DscrReq, EmiAmortReq
from saakshya.contracts.ids import make_ev_id, parse_ev_id
from saakshya.contracts.parsed import BankStatement, FinancialStatements, LoanApplication
from saakshya.kernel.finance import contract_adapter as ca
from saakshya.kernel.finance.amortisation import emi_amort
from saakshya.kernel.finance.balances import average_daily_balance
from saakshya.kernel.finance.bounces import bounce_count
from saakshya.kernel.finance.cashflow import (
    CreditClass,
    cash_deposit_share,
    classify_credits,
    monthly_flows,
    range_flows,
)
from saakshya.kernel.finance.dedupe import dedupe_overlapping
from saakshya.kernel.finance.narration import normalise_narration
from saakshya.kernel.finance.numeric import FinanceInputError, Inconclusive
from saakshya.kernel.finance.periods import coverage_of, range_period
from saakshya.kernel.finance.registry import calc, dscr_proforma, first_year_service
from saakshya.kernel.finance.rows import statement_bounds

ASSUMED_RATE_BPS = 1200  # ASSUMPTION: no rate in the loan application; 12.00 % a year
LOOKBACK_MONTHS = 6  # config bounce lookback (finance_design.md 2.10)


def load_case(case_dir: Path) -> dict[str, list[Any]]:
    out: dict[str, list[Any]] = {"BANK": [], "FS": [], "LOANAPP": []}
    models = {"BANK": BankStatement, "FS": FinancialStatements, "LOANAPP": LoanApplication}
    for path in sorted(case_dir.glob("*-DOC-*.json")):
        family = path.stem.split("-DOC-")[1].split("-")[0]
        if family in models:
            payload = json.loads(path.read_text(encoding="utf-8"))["model"]
            out[family].append(models[family].model_validate(payload))
    return out


def uploaded_twice(stmt: BankStatement) -> BankStatement:
    """The same statement as a second document: new doc hash, so new ev ids and statement id.

    The id follows the generator's own rule for a new document (``STMT-{doc short}-01``, contracts
    0.2.3 pattern), and the copy goes through ``model_validate``, so it is contract-valid (until
    3 Dec 2026 it was built with ``model_copy`` and an ``-COPY`` suffix, which skipped validation)."""
    sha = hashlib.sha256(f"dryrun-copy:{stmt.doc_ev_id}".encode()).hexdigest()
    statement_id = f"STMT-{sha[:6].upper()}-01"
    doc = parse_ev_id(stmt.doc_ev_id)
    rows = [
        txn.model_dump()
        | {
            "ev_id": make_ev_id(sha, "T", parse_ev_id(txn.ev_id).page, parse_ev_id(txn.ev_id).row),
            "statement_id": statement_id,
        }
        for txn in stmt.transactions
    ]
    return BankStatement.model_validate(
        stmt.model_dump()
        | {
            "statement_id": statement_id,
            "doc_ev_id": make_ev_id(sha, "P", doc.page, doc.row),
            "transactions": rows,
        }
    )


def kernel_values(case_dir: Path) -> dict[str, str]:
    docs = load_case(case_dir)
    out: dict[str, str] = {}
    rows = ca.case_rows(docs["BANK"])  # case-level checks; raises FinanceInputError
    out["case: statements / rows"] = f"{len(rows.statements)} / {len(rows.txns)}"
    out["case: ev ids unique across case"] = "True"  # case_rows would have raised otherwise
    deduped = dedupe_overlapping(rows.statements, rows.txns)
    out["dedupe: rows dropped"] = str(len(deduped.dropped))

    applicant = ca.applicant_rows(rows)  # design row 50 (T-CLS-08), added 3 Dec
    txns = dedupe_overlapping(applicant.statements, applicant.txns).kept
    periods = {s.statement_id: statement_bounds(s) for s in applicant.statements}
    keys = frozenset(s.account_holder_key for s in applicant.statements)
    out["applicant rows"] = str(len(txns))
    cov = coverage_of(periods.values())
    out["MONTHS_COVERED (full / partial / gap)"] = (
        f"{len(cov.full_months)} / {len(cov.partial_months)} / {len(cov.gap_months)}"
    )

    abb = average_daily_balance(rows.statements, deduped.kept)
    out["ABB paise (days, status)"] = f"{abb.value} ({abb.covered_days}, {abb.status})"

    classes = classify_credits(txns, periods, keys, frozenset())
    business = sum(1 for c in classes.values() if c is CreditClass.BUSINESS)
    out["credits: business / excluded"] = f"{business} / {len(classes) - business}"
    months = monthly_flows(txns, periods, classes)
    whole = range_flows(months, range_period(months[0].period.start, months[-1].period.end))
    out["RANGE inflow paise"] = str(whole.total_inflow)
    out["RANGE outflow paise"] = str(whole.total_outflow)
    out["RANGE turnover paise"] = str(whole.turnover)
    out["monthly turnover paise"] = ";".join(str(m.turnover) for m in months)
    out["CASH_DEPOSIT_SHARE bp"] = str(cash_deposit_share(txns, classes).share)
    bounces = bounce_count(txns, periods, LOOKBACK_MONTHS)
    out["BOUNCE_COUNT (months used, status)"] = (
        f"{bounces.count} ({bounces.months_used}, {bounces.status})"
    )
    out["rows whose narration_norm differs from the normalised narration"] = str(
        sum(1 for t in rows.txns if t.narration_norm != normalise_narration(t.narration))
    )

    if docs["FS"] and docs["LOANAPP"]:
        fs, app = docs["FS"][0], docs["LOANAPP"][0]
        existing = DscrReq(
            profit_after_tax_paise=fs.profit_after_tax_paise,
            depreciation_paise=fs.depreciation_paise,
            finance_cost_paise=fs.finance_cost_paise,
            principal_repayment_paise=fs.current_maturities_ltd_paise or 0,
        )
        out["DSCR (FY)"] = str(calc(existing).value_text)
        loan = EmiAmortReq(
            principal_paise=app.requested_amount_paise,
            rate_bps=ASSUMED_RATE_BPS,
            tenure_months=app.tenure_months,
        )
        out["proposed loan EMI paise (ASSUMED rate)"] = str(
            emi_amort(loan.principal_paise, loan.rate_bps, loan.tenure_months)
        )
        service = first_year_service(loan)
        out["proposed loan year-1 interest / principal paise"] = (
            str(service)
            if isinstance(service, Inconclusive)
            else f"{service.interest_paise} / {service.principal_paise}"
        )
        out["DSCR_PROFORMA (FY, ASSUMED rate)"] = str(dscr_proforma(existing, loan).value_text)
        free = loan.model_copy(update={"rate_bps": 0})
        out["DSCR_PROFORMA (FY, rate 0 %: lowest possible debt service)"] = str(
            dscr_proforma(existing, free).value_text
        )
    else:
        out["DSCR (FY)"] = "n/a: no FinancialStatements / LoanApplication in case"
    return out


def case_level_checks(case_dir: Path) -> dict[str, str]:
    """Negative checks on the case as a whole (scenario B: three statements)."""
    stmts = load_case(case_dir)["BANK"]
    out: dict[str, str] = {}
    try:
        ca.case_rows([*stmts, stmts[0]])
        out["same statement loaded twice (same id)"] = "accepted"
    except FinanceInputError:
        out["same statement loaded twice (same id)"] = "rejected"
    first = next(s for s in stmts if s.holder_role == "APPLICANT")
    rows = ca.case_rows([*stmts, uploaded_twice(first)])
    deduped = dedupe_overlapping(rows.statements, rows.txns)
    abb = average_daily_balance(rows.statements, deduped.kept)
    out["applicant statement uploaded twice (new doc): rows dropped, ABB"] = (
        f"{len(deduped.dropped)}, {abb.value}"
    )
    return out


if __name__ == "__main__":
    import sys

    root = Path(sys.argv[1] if len(sys.argv) > 1 else "data/scenario_dryrun")
    for case in sorted(root.iterdir()):
        print(case.name, json.dumps(kernel_values(case) | case_level_checks(case), indent=2))
