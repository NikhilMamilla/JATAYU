"""Live demo helper: one set of clean synthetic PDFs for the New case step, and the words to type in.

Synthetic data only. The six files are the generator's scenario A (the clean case), rendered as they are, the same set as
spikes/nikhil/e2e_upload_run.py; the bank details below are the ones that run sent with the statement. Run in the dev
container from the repo root; the folder must live under `data/` (git-ignored):
    PYTHONPATH=.:src python spikes/rishith/demo_live_files.py data/demo-live-files
It writes the PDFs and prints what the presenter types on the New case and upload screens. It prints no password.
"""

import sys
from pathlib import Path

from synthetic.renderers.bank_statement import render_bank_statement
from synthetic.renderers.bureau_report import render_bureau_report
from synthetic.renderers.financial_statements import render_financial_statements
from synthetic.renderers.kyc_pack import render_kyc_pack
from synthetic.renderers.loan_application import render_loan_application
from synthetic.renderers.udyam import render_udyam
from synthetic.scenarios import build_scenario_a

if len(sys.argv) != 2 or Path(sys.argv[1]).parts[0] != "data":
    raise SystemExit("usage: demo_live_files.py data/<folder>")
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)

bundle = build_scenario_a(1)[0]
FILES = (
    ("1-bank-statement.pdf", render_bank_statement(bundle.bank_statements[0]).pdf),
    ("2-kyc.pdf", render_kyc_pack(bundle.kyc_packs[0]).pdf),
    ("3-udyam.pdf", render_udyam(bundle.udyam_records[0]).pdf),
    ("4-bureau-report.pdf", render_bureau_report(bundle.bureau_reports[0]).pdf),
    ("5-financial-statements.pdf", render_financial_statements(bundle.financial_statements[0]).pdf),
    ("6-loan-application.pdf", render_loan_application(bundle.loan_applications[0]).pdf),
)
for name, pdf in FILES:
    (out / name).write_bytes(pdf)


def rupees(paise: int) -> str:
    """Indian grouping, whole rupees: 2000000 rupees -> 20,00,000."""
    digits = str(paise // 100)
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return ",".join(([head] if head else []) + groups + [tail])


application = bundle.loan_applications[0]
print(f"{len(FILES)} PDF files written (scenario A, the clean case, synthetic)")
print("New case: business name   " + (application.applicant_name or "any synthetic name"))
print(f"          amount asked    Rs {rupees(application.requested_amount_paise)}")
print(f"          tenure          {application.tenure_months} months")
print("Bank statement, account details:")
print("          Whose account   Applicant")
print("          Account type    Current")
print("          Account holder  Synthetic Traders")
print("          Bank IFSC       SYNT0000001")
