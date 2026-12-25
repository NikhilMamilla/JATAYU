"""Live demo helper: one set of clean synthetic PDFs for the New case step, and the words to type in.

Synthetic data only. The first seven files are the demo's version of scenario A (`synthetic/demo.py`: figures that agree, a
business name), and the eighth is the bank statement that the prepared case Palmora Agro is missing; the bank details below are the ones that run sent with the statement. Run in the dev
container from the repo root; the folder must live under `data/` (git-ignored):
    PYTHONPATH=.:src python spikes/rishith/demo_live_files.py data/demo-live-files
It writes the PDFs and prints what the presenter types on the New case and upload screens. It prints no password.
"""

import sys
from pathlib import Path

from synthetic.demo import demo_bundle
from synthetic.renderers.bank_statement import render_bank_statement
from synthetic.renderers.bureau_report import render_bureau_report
from synthetic.renderers.financial_statements import render_financial_statements
from synthetic.renderers.gst_return import render_gst_return
from synthetic.renderers.kyc_pack import render_kyc_pack
from synthetic.renderers.loan_application import render_loan_application
from synthetic.renderers.udyam import render_udyam
from synthetic.scenarios import build_scenario_a

if len(sys.argv) != 2 or Path(sys.argv[1]).parts[0] != "data":
    raise SystemExit("usage: demo_live_files.py data/<folder>")
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)

bundle = demo_bundle(build_scenario_a(3)[0], "Vemora Prints")
palmora = demo_bundle(build_scenario_a(2)[0], "Palmora Agro")
# Numbered in the order the upload page asks for them.
FILES = (
    ("1-bank-statement.pdf", render_bank_statement(bundle.bank_statements[0]).pdf),
    ("2-financial-statements.pdf", render_financial_statements(bundle.financial_statements[0]).pdf),
    ("3-kyc.pdf", render_kyc_pack(bundle.kyc_packs[0]).pdf),
    ("4-udyam.pdf", render_udyam(bundle.udyam_records[0]).pdf),
    ("5-loan-application.pdf", render_loan_application(bundle.loan_applications[0]).pdf),
    ("6-gst-return.pdf", render_gst_return(bundle.gst_returns[0]).pdf),
    ("7-bureau-report.pdf", render_bureau_report(bundle.bureau_reports[0]).pdf),
    ("8-palmora-bank-statement.pdf", render_bank_statement(palmora.bank_statements[0]).pdf),
)
for name, pdf in FILES:
    (out / name).write_bytes(pdf)

print(f"{len(FILES)} PDF files written (synthetic)")
print("New case: Business name   Vemora Prints")
print(
    "Upload: files 1 to 7 in this order (choose Credit bureau report by hand for file 7), then Start analysis (file 8 is for Palmora Agro)"
)
print("Bank statement, account details:")
print("          Whose account   Applicant")
print("          Account type    Current")
print("          Account holder  Vemora Prints")
print("          Bank IFSC       SYNT0000001")
