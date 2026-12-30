"""The messages to a customer in English. Short, polite, and never a word about how something was checked."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final

SUBJECT: Final = "Your loan application"
APPROVED: Final = (
    "Dear {name},\n\nThank you for your application. We have approved a loan of {amount} over {months} months at {rate} "
    "a year. The monthly payment would be {emi}.\n\nThis is a draft approval: the papers still have to be signed, and "
    "no money has been paid. We will contact you about the next step.\n\nCredit desk"
)
SENT_BACK: Final = (
    "Dear {name},\n\nThank you for your loan application. To continue, we need the following:\n\n{papers}\n\n"
    "Please upload them or bring them to the branch. If one of them is not available, tell us why.\n\n"
    "This is only a request for papers. It is not a decision on your loan.\n\nCredit desk"
)
SENT_BACK_NO_LIST: Final = (
    "Dear {name},\n\nThank you for your loan application. To continue, we need more information from you. Please "
    "contact the branch.\n\nThis is not a decision on your loan.\n\nCredit desk"
)
REJECTED: Final = (
    "Dear {name},\n\nThank you for your application. We cannot approve this loan.\n\nThe main reason: {reason}\n\n"
    "{again}If you have a question, please contact the branch.\n\nCredit desk"
)
REASONS: Final[Mapping[str, tuple[str, str]]] = {
    "STATEMENT": ("we could not accept the bank statement that you gave us.", "You may apply again with a new statement from your bank."),
    "PAPER": ("we could not accept one of the papers that you gave us.", "You may apply again with fresh copies of your papers."),
    "MISMATCH": ("the papers that you gave us do not fit together.", "You may apply again when the figures in your papers agree."),
    "INCOME": ("the income of the business does not cover the payments.", "You may apply again for a smaller loan or a longer time."),
    "YOUNG": ("the business is too young for this loan.", "You may apply again when it has run for longer."),
    "MISSING": ("some papers are missing.", "You may apply again with all the papers."),
    "STATEMENTS": ("the bank statements that you gave us do not cover the last 6 full months.", "You may apply again with your bank statements for the last 6 months, with no month missing."),
    "AMOUNT": ("the loan is outside the amounts or the time that we offer.", "You may apply again for another amount or time."),
    "CREDIT": ("the credit record does not meet our requirements.", "You may apply again when old dues are paid."),
    "RETURNED": ("too many payments from your account were returned.", "You may apply again after some months without returned payments."),
    "SECTOR": ("we do not lend to this kind of business.", ""),
    "OTHER": ("the application does not meet our conditions for this loan.", "You may apply again at any time."),
}  # fmt: skip
"""The main reason, and what the customer can do."""
PAPERS: Final[Mapping[str, str]] = {
    "BANK_STATEMENT": "your bank statement",
    "FINANCIAL_STATEMENTS": "your financial statements",
    "KYC": "your KYC record",
    "UDYAM": "your Udyam certificate",
    "LOAN_APPLICATION": "your loan application form",
    "GST_RETURN_3B": "your GST return (GSTR-3B)",
    "INVOICES": "invoices, delivery notes and agreements for your largest payments",
    "SALES": "your sales register and a sheet that matches bank receipts with your GST return",
    "MONTH_END": "papers for the large deposits near month end",
    "SAME_PAPER": "the same paper again, in the name and PAN of your business",
    "UDYAM_FRESH": "your current Udyam certificate, downloaded from the Udyam portal",
    "STATEMENT_FRESH": "your bank statement again, sent by your bank or downloaded from net banking",
    "COPY_FRESH": "a fresh copy of the document, straight from where it was issued",
    "FAMILY": "a list of companies in which you or your family have a share",
    "GST_LATE": "the GST return that has not been filed yet",
    "ACCOUNTS_SIGNED": "financial statements signed by your accountant",
    "NOTE_RETURNED": "a short note on the cheques that bounced",
    "BANK_6_MONTHS": "your bank statements for the last 6 months, with no month missing",
    "SETTLED": "a letter from the lender if an old loan is settled",
    "CREDIT_REPORT": "a recent credit report",
    "CASH_BOOK": "cash book or bills for the cash sales",
    "ORDERS": "the contract or orders of your largest buyer",
}
WARN: Final = ("fraud", "circle", "circular", "fake", "forged", "suspicious", "suspect", "cheat", "tamper", "score", "grade", "POL-", "CHK_")  # fmt: skip
"""Words that may warn a dishonest customer. A draft never has one; if the officer types one, the page says so."""
