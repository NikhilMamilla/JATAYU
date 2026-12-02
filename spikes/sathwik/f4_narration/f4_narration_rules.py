"""Spike F4: precision / recall of the kernel narration rules on a hand-written labelled corpus.

Throwaway experiment. Strings are SYNTHETIC, written in commonly seen Indian bank styles, NOT taken
from real statements and NOT from the generator's vocabulary (that is requested from Nikhil).
Run from the repo root:
    docker compose -f docker/docker-compose.yml run --rm dev python spikes/sathwik/f4_narration/f4_narration_rules.py
"""

from __future__ import annotations

import sys
from collections.abc import Callable

sys.path.insert(0, "src")

from saakshya.kernel.finance import narration as n  # noqa: E402

RULES: dict[str, Callable[[str], bool]] = {
    "CASH": lambda s: n.matches(n.CASH_DEPOSIT, s),
    "BOUNCE": n.is_return,
    "EMI": n.is_emi,
    "SALARY": lambda s: n.matches(n.SALARY, s),
    "REVERSAL": lambda s: n.matches(n.REVERSAL, s),
    "GST_PAYMENT": lambda s: n.matches(n.GST_PAYMENT, s),
    "LOAN_DISBURSAL": lambda s: n.matches(n.LOAN_DISBURSAL, s),
}

POSITIVE: dict[str, list[str]] = {
    "CASH": [
        "CASH DEP BRANCH 0042",
        "BY CASH",
        "CASH DEPOSIT SELF",
        "CDM DEPOSIT 778812",
        "CSH DEP KPHB",
        "CASHDEP/HYD/0012",
        "CASH CR 4521",
        "BY CASH-AMEERPET",
        "CASH DEPOSIT BY RAVI",
        "CDM/0045/SECBAD",
    ],
    "BOUNCE": [
        "CHQ RET 000123 INSUFF FUNDS",
        "NACH RTN INSUFF BAL",
        "ECS RETURN UMRN 7781",
        "I/W CHQ RTN 000451",
        "O/W RTN 4471",
        "RETURN CHGS 590",
        "CHEQUE BOUNCED",
        "CHQ DISHONOURED FUNDS INSUFFICIENT",
        "ACH DR RETURN",
        "INWARD CLG RET 000877",
        "NACH RTN CHG+GST",
        "EXCEEDS ARRANGEMENT 000992",
    ],
    "EMI": [
        "NACH DR HDFC LOAN",
        "EMI 5/36 BAJAJ FIN",
        "LOAN REPAYMENT TL 7781",
        "ECS DR LOAN A/C 4410",
        "SI LOAN 99812",
        "LOAN EMI 12",
        "ACH DEBIT TATA CAPITAL",
        "INSTALLMENT 7 OF 24",
        "TERM LOAN INST 0091",
        "LOAN INSTL 556",
        "EMI FOR VEHICLE LOAN",
    ],
    "SALARY": [
        "SALARY NOV 2026",
        "SAL CR NOV",
        "PAYROLL ACME TECH",
        "SALARY CREDIT",
        "SAL FOR OCT",
        "WAGES MAR",
        "NEFT SALARY ABC LTD",
        "SALARIES PAID",
        "STIPEND DEC",
        "SAL ADV",
    ],
    "REVERSAL": [
        "REV NEFT 991827",
        "REVERSAL OF CHGS",
        "REFUND FROM MERCHANT",
        "UPI TXN REVERSED",
        "IMPS REV 3312",
        "REFUNDED BY AMAZON",
        "CHG REVERSAL",
        "POS REV 00921",
        "REFUND OF EXCESS PAYMENT",
        "UPI/REV/88123",
    ],
    "GST_PAYMENT": [
        "GST PMT CPIN 24071200",
        "GSTN CHALLAN 7781",
        "GST PAYMENT OCT",
        "CBIC GST 0912",
        "GST CHALLAN 334",
        "CPIN 24071200991",
        "GST TAX PAID",
        "GST DEP 1122",
        "NEFT GSTN",
        "GSTPMT 445",
    ],
    "LOAN_DISBURSAL": [
        "LOAN DISB TL 778812",
        "LOAN DISBURSEMENT CR",
        "DISBURSAL OD LIMIT",
        "LOAN DISBURSED",
        "LOAN DISBURSAL A/C 9912",
        "TL DISBURSEMENT",
        "MSME LOAN DISB",
        "DISBURSED BY NBFC",
        "LOAN DISBT 445",
        "CC DISBURSAL",
    ],
}

NEGATIVE: dict[str, list[str]] = {
    "CASH": [
        "NEFT CASHEW TRADERS",
        "UPI/PAY BY CASHFREE",
        "CASHBACK PROMO CREDIT",
        "CDMA TELECOM",
        "CASH WDL ATM 0091",
        "ATM CASH WITHDRAWAL",
        "CASHIER CHQ ISSUE",
        "CASHLESS CLAIM",
        "RTGS TO CASH N CARRY",
        "CASH MGMT SERVICE FEE",
    ],
    "BOUNCE": [
        "RETURN GIFTS PVT LTD",
        "TAX RETURN FILING FEES",
        "RETURNABLE DEPOSIT",
        "RETAIL SALES",
        "RTGS TO SUPPLIER",
        "BOUNCY CASTLE RENTALS",
        "RET SHOP PURCHASE",
        "ITR RETURN FEE",
        "RETURN TICKET IRCTC",
        "NACH DR HDFC LOAN",
    ],
    "EMI": [
        "EMILY STORES",
        "PREMIUM CHEMICALS",
        "NACH DR ICICI PRU MF SIP",
        "NACH DR LIC PREMIUM",
        "ACH DR BSE STAR MF",
        "SIP HDFC MF",
        "NEFT TO SHREE TRADERS",
        "RENT NOV",
        "LOAN DISB TL 778812",
        "ECS DR INSURANCE PREMIUM",
        "SEMINAR FEES",
    ],
    "SALARY": [
        "SALARYPRO SOFTWARE",
        "SAL ENTERPRISES",
        "SALT TRADERS",
        "SALE PROCEEDS",
        "SALES NOV",
        "PAYROLLING SERVICES INV",
        "SALMAN KHAN",
        "UPI SALIM",
        "SALON EXPENSES",
        "SALVAGE SALE",
    ],
    "REVERSAL": [
        "REVENUE COLLECTION A/C",
        "REVATHI STORES",
        "PREVIOUS BALANCE ADJ",
        "REVIEW FEES",
        "REVOLVING CREDIT",
        "REFUNDABLE DEPOSIT PAID",
        "NEFT TO REVA MOTORS",
        "REVISED INVOICE PMT",
        "REV SEMINAR",
        "REVERSE CHARGE GST",
    ],
    "GST_PAYMENT": [
        "AGASTYA TRADERS",
        "GSTR FILING FEES CA",
        "AUGUST RENT",
        "CA FEES GST INV",
        "GST REFUND CR",
        "GSTIN UPDATE",
        "GUEST HOUSE",
        "VIGIL SECURITY",
        "GST INPUT CREDIT",
        "CPI INDEX FUND",
    ],
    "LOAN_DISBURSAL": [
        "LOAN EMI 5 OF 36",
        "DISBURSING AGENT FEES",
        "LOAN REPAYMENT",
        "LOAN A/C INT",
        "DISB CHARGES",
        "LOAN PROCESSING FEE",
        "NACH DR HDFC LOAN",
        "LOANI ENTERPRISES",
        "LOAN CLOSURE",
        "PRE DISBURSAL DOC FEE",
    ],
}


def main() -> None:
    total_pos = sum(len(v) for v in POSITIVE.values())
    total_neg = sum(len(v) for v in NEGATIVE.values())
    print(f"corpus: {total_pos} positive, {total_neg} negative strings over {len(RULES)} rules")
    print(f"{'rule':15s} {'TP':>3s} {'FN':>3s} {'FP':>3s} {'TN':>3s}  precision  recall")
    failures: list[str] = []
    for name, rule in RULES.items():
        tp = sum(rule(s) for s in POSITIVE[name])
        fn = len(POSITIVE[name]) - tp
        fp = sum(rule(s) for s in NEGATIVE[name])
        tn = len(NEGATIVE[name]) - fp
        prec = f"{tp}/{tp + fp}" if tp + fp else "n/a"
        print(f"{name:15s} {tp:3d} {fn:3d} {fp:3d} {tn:3d}  {prec:>9s}  {tp}/{tp + fn}")
        failures += [f"  {name}: MISSED  {s!r}" for s in POSITIVE[name] if not rule(s)]
        failures += [f"  {name}: WRONGLY MATCHED  {s!r}" for s in NEGATIVE[name] if rule(s)]
    print("failures:" if failures else "failures: none")
    print("\n".join(failures))


if __name__ == "__main__":
    main()
