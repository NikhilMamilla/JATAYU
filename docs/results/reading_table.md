# Which files the app reads, and which it refuses

**All files are made up.** They were drawn by our own generators. The table says how the app treats each kind of
file. It does not say how it does on a real bank's or a real customer's file.

Every file went through the real upload service, the real worker and the real API, on commit
`3678cd922423c994b363bd7761e44224cd70a907`. The helper is `Desk` from the API tests: it hands the file to the upload service directly, and uses the API to open the case,
start the analysis and read the result. No browser was used.

```bash
python -m tests.ingestion.reading_table docs/results/reading_table.md "$(git rev-parse HEAD)"
```

- **Rows read** is the number of payments stored from a statement. "of 150" is how many the whole statement was drawn with.
- **Code:** an `E-UPL` code comes at the upload, before any analysis. An `E-ING` code comes from reading the file. A
  name such as `PAGE_SEQUENCE` is a finding on a file that was read.
- **What the app says:** for a file refused at the upload, the web page's sentence for the code. For the others, the
  summary of Intake's finding. Empty means that Intake said nothing about that file.
- The reading status comes from the API. The code, the finding and the rows come from the database of the same run,
  because the API shows them only when a case gets as far as the review.

## Bank statements that should be read

| File | Read or refused | Code | What the app says | Rows read |
|---|---|---|---|---|
| layout L1 | read |  |  | 148 of 148 |
| layout L2 | read |  |  | 148 of 148 |
| layout L3 | read |  |  | 148 of 148 |
| layout C2 | read |  |  | 162 of 162 |
| lab statement | read, with a warning | `EXTRACTION_FAILED` | The statement prints no opening balance, so its first row could not be checked against it. | 192 of 192 |
| bank style `dates-in-words` | read |  |  | 40 of 40 |
| bank style `short-years` | read, with a warning | `EXTRACTION_FAILED` | The statement prints no opening balance, so its first row could not be checked against it. | 40 of 40 |
| bank style `serial-and-units` | read, with a warning | `EXTRACTION_FAILED` | The statement prints no opening balance, so its first row could not be checked against it. | 40 of 40 |
| bank style `branch-column` | read |  |  | 40 of 40 |
| bank style `balance-with-marker` | read, with a warning | `EXTRACTION_FAILED` | The statement prints no opening balance, so its first row could not be checked against it. | 40 of 40 |
| bank style `newest-first` | read, with a warning | `EXTRACTION_FAILED` | The statement prints no opening balance, so its first row could not be checked against it. | 40 of 40 |
| bank style `two-line-header` | read, with a warning | `EXTRACTION_FAILED` | The statement prints no opening balance, so its first row could not be checked against it. | 40 of 40 |

## Bank statements that should be refused, or read with a warning

| File | Read or refused | Code | What the app says | Rows read |
|---|---|---|---|---|
| every page a picture (lab) | refused | E-ING-011 | A page of this document is a picture (a scan or a photo). The app does not read pictures, so the document was not used. Ask the customer for the original PDF, not a scan or a photo. | 0 of 192 |
| only page 2 a picture (lab) | refused | E-ING-011 | A page of this document is a picture (a scan or a photo). The app does not read pictures, so the document was not used. Ask the customer for the original PDF, not a scan or a photo. | 0 of 192 |
| protected with a password (lab) | refused at the upload | E-UPL-003 | This PDF is password-protected and the password is missing or wrong. | 0 |
| last page missing (layout L1; that page holds no rows) | read, with a warning | `PAGE_SEQUENCE` | The pages of this bank statement are numbered 1, 2, 3, 4 of 5, so a page is missing. Its rows are not in the analysis. Ask the customer for the full statement from the bank. | 148 of 148 |
| page 2 missing (lab, with page numbers added) | read, with a warning | `BALANCE_BREAK`, `EXTRACTION_FAILED`, `PAGE_SEQUENCE` | At the marked row the statement prints a balance of ₹66,89,978.35, but its own amounts give ₹63,71,339.90. A number was changed or misprinted. The statement prints no opening balance, so its first row could not be checked against it. The pages of this bank statement are numbered 1, 3, 4, 5, 6, 7, 8, 9 of 9, so a page is missing. Its rows are not in the analysis. Ask the customer for the full statement from the bank. | 169 of 192 |
| 5,000 random bytes, named .pdf | refused at the upload | E-UPL-002 | This file is not a PDF. Upload the document as a PDF. | 0 |
| a PNG picture renamed to .pdf | refused at the upload | E-UPL-002 | This file is not a PDF. Upload the document as a PDF. | 0 |
| an empty file | refused at the upload | E-UPL-007 | This file is empty. | 0 |
| one byte over the size limit (25 MB) | refused at the upload | E-UPL-005 | This file is too large. | 0 |

## Other papers

The first six went into one case, as an officer would send them.

| File | Read or refused | Code | What the app says | Rows read |
|---|---|---|---|---|
| loan application | read |  |  |  |
| KYC record | read |  |  |  |
| Udyam certificate | read |  |  |  |
| financial statements | read |  |  |  |
| credit bureau report | read |  |  |  |
| GST return (GSTR-3B) | read |  |  |  |
| GST return (GSTR-3B), public form | read |  |  |  |
| income tax return (ITR) | refused | E-ING-004 | Part of a document could not be extracted and was not used. |  |

## Other papers that should be refused

| File | Read or refused | Code | What the app says | Rows read |
|---|---|---|---|---|
| KYC record as a photo | refused | E-ING-004 | Part of a document could not be extracted and was not used. |  |
| GST return in the bank statement's place | refused | E-ING-004 | Part of a document could not be extracted and was not used. | 0 |
| KYC record with a password | refused at the upload | E-UPL-003 | This PDF is password-protected and the password is missing or wrong. |  |
| ITR cut off in the middle | refused at the upload | E-UPL-004 | This file is damaged and could not be read. Upload a fresh copy. |  |

## Left out

- **GSTR-1.** No generator in this repo draws one: both GST generators make GSTR-3B only. The app has no reader for
  GSTR-1 either (`docs/architecture/DECISIONS_LOG.md`, item 63), so this table must not be read as if it did.
- **The right password.** The table shows only that a file with a password is stopped at the upload, not that it is
  read after the password is typed.
- **The upload over HTTP.** An empty file never gets that far: the web page stops it first with the same sentence, and
  the upload request itself refuses a size of 0.
- Files of two kinds with the same trouble, such as a financial statement as a photo, were not each tried.
