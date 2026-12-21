# Upload screen on the real upload API, Mon 21 Dec 2026, 16:28 UTC (synthetic files)
Code: `integration` `9a58856` plus this change. Headless Chrome 159, API in store mode with `SAAKSHYA_ORIGINALS_DIR` set. The
files are our own synthetic PDFs, uploaded to a new, unseeded case. No password is in any file here. All four PNGs were opened
and read: no password, token or personal data; the password field is empty.

| Screenshot | What it shows |
|---|---|
| `UP-01-upload-screen.png` | no STUB note; the screen says that the analysis cannot read uploaded documents yet |
| `UP-02-stored.png` | the server's answer for a Udyam certificate, with the server's document id |
| `UP-03-not-a-pdf.png` | a text file named `.pdf` is refused: E-UPL-002 |
| `UP-04-password.png` | a protected PDF after one wrong password |

Also in `run_log.txt`: the same file again is a duplicate, an 8 MB file goes up in two parts, and the right password stores
the protected file.

**What was in the store afterwards** (`spikes/rishith/upload_run_helper.py report`): 4 original files, 4 documents (UDYAM,
FINANCIAL_STATEMENTS, BANK_STATEMENT, KYC), 0 bank slots; audit: 4 DOCUMENT_REGISTERED, 1 DOCUMENT_REJECTED, 1
DOCUMENT_UNLOCK_FAILED.

**What does not work yet.** The real worker then ran on this case and refused every document: BANK_STATEMENT with E-ING-010 and
the other three with E-ING-004. The case ended at NEEDS_DOCS. Uploading is WORKING; analysing an uploaded document is PLANNED.

To repeat this and the other Week 3 browser checks in one go: `spikes/rishith/demo_machine_check.ps1`.
