# Parser corpus: bank statements that try to break the reader

Synthetic PDFs, drawn at test time by `tests/ingestion/corpus/cases.py` (no file is committed), read by the real bank
parser and converted into the contract `BankStatement`, as the ingestion service does. Written by
`python -m tests.ingestion.corpus.report`. Checked by `tests/ingestion/corpus/test_corpus.py`.

These are statements we drew. They say how the reader copes with each shape, not how it does on any real bank's file.

Outcomes: **EXACT** every date, direction, amount and balance as drawn, nothing flagged. **FLAGGED** the values differ
from the true ones and the reader says so (a balance break or an issue). **REFUSED** nothing is taken, with the
catalogue code. **NARRATION WRONG** the numbers are exact, but a narration is joined to the wrong row.
**SILENT WRONG** a number is wrong and nothing says so: the only real failure.

| Case | Expected | Got |
|---|---|---|
| columns in another order | EXACT | EXACT |
| missing header | REFUSED E-ING-004 | REFUSED E-ING-004 |
| duplicated row | FLAGGED | FLAGGED |
| mixed date formats | REFUSED E-ING-008 | REFUSED E-ING-008 |
| negative balance | EXACT | EXACT |
| letters inside an amount | REFUSED E-ING-004 | REFUSED E-ING-004 |
| very large amount | EXACT | EXACT |
| amount over the contract limit | REFUSED E-ING-004 | REFUSED E-ING-004 |
| empty page | EXACT | EXACT |
| page repeated | FLAGGED | FLAGGED |
| page missing | FLAGGED | FLAGGED |
| last page missing | SILENT WRONG | SILENT WRONG |
| unusual Unicode in a narration | EXACT | EXACT |
| 300 rows | EXACT | EXACT |
| narration above the amount line | NARRATION WRONG | NARRATION WRONG |

## What the corpus found

- **Last page missing: SILENT WRONG.** A statement that prints no closing balance and no page numbers loses its last
  page without a trace: every row that is left adds up. Within one statement only a printed closing balance (the
  reader checks one when the summary prints it) or the printed page numbers can show it. Since H4 the reader
  compares the "Page x of y" numbers with the physical pages and raises `PAGE_SEQUENCE` for a page missing, repeated or
  out of order; a lost first or last page with no printed total is still not seen. Across statements, the carry-forward check of H1 shows it when the next statement of the
  account is given: the next one does not open where this one ends.
- **Narration above the amount line: NARRATION WRONG.** Some layouts print the first line of a narration above the
  date and amount line. The reader joins that line to the row before. The numbers stay exact, but the payer or
  payee read from the narration can be the wrong one. Not fixed: telling a line that ends one row from one that
  starts the next needs the layout's line spacing, a guess we do not make yet.
- **A bidi override or a zero-width space in a narration** is kept as printed. The hidden-text scanner flags the file
  (`ZERO_WIDTH_OR_HOMOGLYPH`, a HIDDEN_TEXT finding), but the evidence excerpt shows the text as it is.
- **A reference column with a label the reader does not know** (for example `Cheque/Ref`) is read as part of the
  narration. The numbers stay exact (found while probing layouts for H2).
- A date and time in the date column, and a header the reader does not know, are refused, never guessed.
