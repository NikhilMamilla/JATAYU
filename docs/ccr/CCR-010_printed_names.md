# CCR-010: the name each paper prints
Requested by: Nikhil   Date: Thu 24 Dec 2026   Needed by: Thu 24 Dec 2026

Status: **PROPOSED.** It becomes APPROVED when Nikhil merges the PR that carries it.

## What changes in contracts
Three optional fields in `src/saakshya/contracts/parsed.py`, all `UntrustedText | None = None`:
1. `GstReturn.legal_name`
2. `FinancialStatements.entity_name`
3. `BankStatement.holder_name`

Each may have an entry of the same name in `field_ev_ids`. No existing field, enum, code or default changes, so every stored record stays valid.

## Why
A GST return, a set of accounts or a bank statement of ANOTHER company was accepted with grade A and no warning, because these three types carried no name. KYC, Udyam and the credit report were already compared. Found on Thu 24 Dec by uploading mixed papers.

## Who uses it
Credit Risk's `kyc_match` compares each printed name with the KYC name, by the same rules as the application and the credit report. A different name is `KYC_IDENTITY_MISMATCH` (CRITICAL), so `POL-KYC-001` fails and the loan is blocked. A paper that prints no name decides nothing. For bank statements only the applicant's own accounts are compared.

## Tests
`tests/credit_risk/test_checks.py` (three papers, one at a time, and a clean set), `tests/ingestion/parsers/test_bank_styles.py` (the printed holder), `tests/lab/test_make.py`.
