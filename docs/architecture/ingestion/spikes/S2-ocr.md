# Spike S2: OCR reliability and the confidence threshold

Owner: Hansika. Run: Thu 3 Dec 2026, dev container (WSL laptop, 12 logical CPUs). Code: `spikes/hansika/s2_ocr/run.py`
(throw-away, never imported by `src/`). Every number below is copied from that script's final run. The run is seeded
and deterministic: two consecutive runs gave identical counts, and only the timings differed. Libraries: Tesseract
5.3.0 (`eng`), pytesseract 0.3.13, pypdfium2 5.15.2, Pillow 13.0.0, numpy 2.5.5. No new dependency.

## Question

How reliable is OCR on bank-statement dates and amounts, and is `ocr_min_confidence` = 70 (`config/app.yaml`) a safe
threshold? Specifically, for risk R8: how many **wrong** values carry a confidence of 70 or more, and how many of those
does the running-balance check (stage 7, R-OCR-02) catch?

## Method

- **Pages:** S1's synthetic statement (Helvetica 8 pt, 40 rows a page, two pages) is rendered with pypdfium2 in
  greyscale, then degraded with Pillow and numpy to imitate a scan. There are ten conditions:
  - clean at 300, 200, 150 and 100 dpi;
  - 300 dpi with each of: Gaussian blur 1.2 px, Gaussian noise sigma 25, JPEG quality 25, a 1.5 degree skew, or low
    contrast (ink grey 140 on paper grey 230);
  - a "poor scan" combining 150 dpi, blur 1, noise 15 and JPEG 40.
- **Layouts:** each condition runs on three pipelines:
  - **unruled:** the statement without grid lines;
  - **ruled, as rendered:** with grid lines, OCR'd directly;
  - **ruled, lines removed:** with grid lines, after a simple line remover paints white every horizontal or
    vertical run of dark pixels (grey below 128) of at least 100 px at 300 dpi, scaled with dpi.
- **OCR:** `pytesseract.image_to_data` with `--psm 6` on the full page. The word confidence is floored to an integer
  percent, as the `confidence_pct` field requires.
- **Matching:** each word goes to a row by its baseline and to a column by S1's column bounds. A cell's value is its
  words joined, and its confidence is the minimum over those words. Each cell is compared with the generator's exact
  text and scored **correct**, **wrong** or **missing**. Three cells are scored per row: the date, the debit or credit,
  and the balance. That gives 240 tokens per condition. Text found in a cell that should be empty counts as "phantom".
- **Balance check:** on the OCR values, previous balance + credit - debit must equal the stated balance, in integer
  paise. A row is BREAK if the sum fails and "unverifiable" if any value does not parse. A wrong amount counts as
  caught if its row or the next row is BREAK or unverifiable. The fixture concatenates one statement per seed, so the
  ground truth itself breaks where one statement ends and the next begins. At each such boundary the check restarts
  from that statement's own opening balance, so a fixture seam is never counted as a catch. (Corrected on Fri 4 Dec
  2026: the first version of the script did not handle the seams. Re-running with the correction left every count in
  this note unchanged.)
- **Date check (added in this spike):** an OCR date must parse as `dd-mm-yyyy`, fall inside the statement period
  (1 Apr 2025 to 31 Mar 2026) and not break row order against its neighbours.
- **Usable pipelines:** "unruled" and "ruled, lines removed". "Ruled, as rendered" is shown for comparison but left
  out of the pooled sections, because Week 2 will not OCR ruled pages without removing the lines first.
- **Logging:** a handler on the root logger captures every record during OCR and checks it for document text. A bad
  Tesseract config is passed once to see what the error carries.

## Fixtures

All generated in the script from synthetic scenario A rows (`synthetic.scenarios.clean`, seeds 1-10), with exact
integer-paise ground truth. Nothing binary is committed and no real document is used.

## Results

### 1. Accuracy per condition (240 tokens each)

"Wrong >= 70" is the dangerous case: a wrong value that the threshold would accept. "Min correct" is the lowest
confidence of a correct token, and "max wrong" the highest confidence of a wrong one. "Phantom" counts empty cells
that received text. "ms/page" is line removal plus OCR, without rasterising. Timings vary with machine load: the
previous run measured 1,808 ms for clean 300 dpi unruled.

| Layout | Condition | correct | wrong | missing | wrong >= 70 | min correct | max wrong | phantom | ms/page |
|---|---|---|---|---|---|---|---|---|---|
| unruled | clean 300 dpi | 240 | 0 | 0 | 0 | 71 | - | 0 | 2,429 |
| unruled | clean 200 dpi | 240 | 0 | 0 | 0 | 81 | - | 0 | 2,065 |
| unruled | clean 150 dpi | 216 | 24 | 0 | 24 | 77 | 84 | 0 | 1,738 |
| unruled | clean 100 dpi | 136 | 104 | 0 | 6 | 14 | 81 | 0 | 1,089 |
| unruled | blur 1.2 px | 239 | 1 | 0 | 0 | 85 | 0 | 0 | 2,918 |
| unruled | noise sigma 25 | 238 | 2 | 0 | 0 | 79 | 0 | 0 | 4,994 |
| unruled | JPEG quality 25 | 240 | 0 | 0 | 0 | 70 | - | 0 | 3,234 |
| unruled | skew 1.5 deg | 236 | 4 | 0 | 0 | 27 | 45 | 0 | 3,155 |
| unruled | low contrast | 240 | 0 | 0 | 0 | 72 | - | 0 | 2,174 |
| unruled | poor scan | 193 | 47 | 0 | 16 | 0 | 89 | 0 | 2,158 |
| ruled, as rendered | clean 300 dpi | 3 | 231 | 6 | 2 | 10 | 75 | 75 | 2,373 |
| ruled, as rendered | clean 200 dpi | 0 | 237 | 3 | 7 | - | 77 | 70 | 2,074 |
| ruled, as rendered | clean 150 dpi | 0 | 227 | 13 | 0 | - | 42 | 52 | 1,923 |
| ruled, as rendered | clean 100 dpi | 0 | 208 | 32 | 0 | - | 61 | 57 | 1,759 |
| ruled, as rendered | blur 1.2 px | 82 | 149 | 9 | 0 | 0 | 44 | 80 | 2,265 |
| ruled, as rendered | noise sigma 25 | 6 | 223 | 11 | 0 | 35 | 69 | 72 | 5,908 |
| ruled, as rendered | JPEG quality 25 | 9 | 224 | 7 | 0 | 0 | 59 | 76 | 2,419 |
| ruled, as rendered | skew 1.5 deg | 0 | 141 | 99 | 0 | - | 45 | 55 | 2,684 |
| ruled, as rendered | low contrast | 5 | 228 | 7 | 1 | 0 | 75 | 69 | 2,099 |
| ruled, as rendered | poor scan | 0 | 228 | 12 | 16 | - | 82 | 73 | 2,121 |
| ruled, lines removed | clean 300 dpi | 240 | 0 | 0 | 0 | 71 | - | 0 | 3,507 |
| ruled, lines removed | clean 200 dpi | 240 | 0 | 0 | 0 | 81 | - | 0 | 2,493 |
| ruled, lines removed | clean 150 dpi | 164 | 76 | 0 | 16 | 38 | 85 | 20 | 1,829 |
| ruled, lines removed | clean 100 dpi | 149 | 91 | 0 | 5 | 0 | 78 | 0 | 1,376 |
| ruled, lines removed | blur 1.2 px | 90 | 134 | 16 | 1 | 0 | 71 | 39 | 3,558 |
| ruled, lines removed | noise sigma 25 | 117 | 116 | 7 | 17 | 0 | 96 | 19 | 6,907 |
| ruled, lines removed | JPEG quality 25 | 228 | 12 | 0 | 1 | 0 | 91 | 0 | 5,765 |
| ruled, lines removed | skew 1.5 deg | 0 | 141 | 99 | 0 | - | 45 | 55 | 6,996 |
| ruled, lines removed | low contrast | 5 | 228 | 7 | 1 | 0 | 75 | 69 | 5,624 |
| ruled, lines removed | poor scan | 0 | 228 | 12 | 16 | - | 82 | 73 | 3,292 |

On skewed, low-contrast and poor-scan pages, "lines removed" gives exactly the same results as "as rendered": the line
remover found nothing to remove. A 1.5 degree skew breaks the straight pixel runs it looks for. In the low-contrast and
poor-scan conditions, the line pixels are probably lighter than the fixed grey-128 cut-off (not measured separately).

### 2. What the high-confidence errors look like

The usable pipelines produced 1,208 wrong tokens, of which 217 had a confidence of 60 or more. Typical cases (truth ->
OCR read, confidence):

- Grid-line remnants: `7,94,975.40` -> `|7,94,975.40` (92); `35,002.15` -> `35,002.15|` (96).
- Trailing punctuation on dates at 150 dpi: `05-10-2025` -> `05-10-2025,` (84). This accounts for all 24 wrong
  tokens in "unruled, clean 150 dpi".
- Lost or wrong separators: `11,50,351.99` -> `11,50,35199` (91); `6,64,946.82` -> `6,64,946,82` (85).
- Real digit substitutions: `35,011.22` -> `36,011.22` (86); `34,988.69` -> `34,968.69` (82);
  `05-01-2026` -> `06-01-2026` (88); `10-10-2025` -> `40-10-2025` (91).

### 3. Threshold sweep, usable pipelines pooled (amount tokens)

| Threshold | accepted | accepted but wrong | correct but rejected | missing | pages flagged (of 40) |
|---|---|---|---|---|---|
| 0 | 3,135 | 813 | 0 | 65 | 10 |
| 50 | 2,366 | 112 | 68 | 65 | 24 |
| 60 | 2,267 | 68 | 123 | 65 | 24 |
| 70 | 2,174 | 44 | 192 | 65 | 24 |
| 80 | 2,029 | 25 | 318 | 65 | 34 |
| 85 | 1,929 | 15 | 408 | 65 | 39 |
| 90 | 1,700 | 8 | 630 | 65 | 40 |
| 95 | 577 | 1 | 1,746 | 65 | 40 |

A page is flagged if any of its date or amount tokens is missing or below the threshold. Per condition, at 70 the clean
300 dpi and clean 200 dpi pages are not flagged, on either usable pipeline (0 of 2). At 80, clean 300 dpi pages are
flagged (2 of 2) because the lowest correct confidence there is 71. Unruled JPEG 25, low contrast and clean 150 dpi go
the same way: 0 of 2 flagged at 70, 2 of 2 at 80. At 80, only clean 200 dpi stays fully unflagged, while unruled blur
and unruled noise keep one page of two unflagged.

Confidence distribution of amount tokens (usable pipelines):

| Confidence | correct | wrong |
|---|---|---|
| 0-49 | 68 | 701 |
| 50-59 | 55 | 44 |
| 60-69 | 69 | 24 |
| 70-79 | 126 | 19 |
| 80-89 | 312 | 17 |
| 90-100 | 1,692 | 8 |

### 4. Do the checks catch the dangerous errors?

Wrong amounts with confidence >= 70, against rows flagged by the balance check (BREAK or unverifiable):

| Layout | Condition | wrong amounts >= 70 | caught |
|---|---|---|---|
| unruled | clean 100 dpi | 6 | 6 |
| unruled | poor scan | 12 | 12 |
| ruled, lines removed | clean 150 dpi | 4 | 4 |
| ruled, lines removed | clean 100 dpi | 5 | 5 |
| ruled, lines removed | noise sigma 25 | 16 | 16 |
| ruled, lines removed | JPEG quality 25 | 1 | 1 |
| | **total** | **44** | **44** |

Self-check: the run handled 90 statement boundaries as new openings. It found 0 BREAKs on a row whose own OCR values,
and the previous row's, were all correct. The check therefore raises no false breaks on correctly read rows.

**Dates:** 59 wrong dates had a confidence of 70 or more, and the balance check does not look at dates. The date check
caught 58 of them, all as unparseable (outside the period: 0, out of order: 0). **One got through:** in "unruled, poor
scan", `05-01-2026` was read as `06-01-2026` at confidence 88. The wrong date is inside the period and still in row
order.

### 5. Logging

pytesseract emitted 2 log records during OCR (logger `pytesseract`), and neither carried document text. A bad config
raised `TesseractError`. The script did not print its message, because it may carry tool output.

## Verdict

**OCR is accurate on clean scans at 200-300 dpi (240/240 tokens, no wrong token, in both usable pipelines). Confidence
alone is not a safe guard.** At `ocr_min_confidence` = 70, 44 of 2,174 accepted amounts (2.0 %) are wrong, with
confidences up to 96. Raising the threshold does not remove the problem. At 90, 8 wrong amounts are still accepted,
while 630 correct ones are rejected and every page is flagged. At 80, even clean 300 dpi pages are flagged.

**Keep 70, together with two checks that are mandatory for OCR rows:**

1. **The balance check (R-OCR-02).** OCR rows are accepted only if they pass it. It caught 44/44 of the dangerous
   amount errors.
2. **A date check.** The date must parse, fall inside the statement period and keep row order. It caught 58/59 of the
   dangerous date errors.

A page with any token below 70, a balance break or a failed date check is flagged `LOW_OCR_CONFIDENCE`, and the officer
confirms its values (D20). The one remaining error type, a plausible wrong date read with high confidence, goes into
the Risks section. `ocr_dpi` = 300 stays.

**Ruled tables need line removal before OCR:** clean 300 dpi goes from 3/240 to 240/240 correct. The simple remover
fails on skewed, low-contrast and poor-scan pages. In Week 2, deskew and adaptive binarisation must run before line
removal. Until then, those pages are flagged rather than silently wrong: their dangerous-error counts are shown in
section 1, and every page in those conditions was flagged at 70.

**Time is the main design consequence.** OCR takes 1.1-7.0 s a page in this run, and 2.4-3.5 s on a clean 300 dpi page.
At 2.4 s a page, the 120 s `parse_timeout_s` covers about 49 scanned pages, so a 300-page scanned statement would be
killed as `E-ING-001`. CCR-001 Addendum D.1 asks how OCR should be budgeted.

## Risks

- **S2-R1, plausible wrong dates:** a misread digit that still gives a date inside the period and in row order is not
  caught by any check (1 of 59 here). It affects only which day a transaction lands on, not its amount or the balance.
  The value-date column, where a statement has one, could cross-check it in Week 2 (not measured).
- **S2-R2, synthetic scans:** the degradations are synthetic (blur, noise, JPEG, skew, contrast) on one font at
  one size. Real scans add stamps, handwriting, folds, colour backgrounds and other fonts. Real error rates cannot be
  measured before the J2 gate clears.
- **S2-R3, small samples:** each condition has 240 tokens, and the dangerous-error totals (44 amounts, 59 dates) are
  small. "44/44 caught" shows the mechanism works. It is not a measured catch rate.
- **S2-R4, the balance check needs a readable balance column:** an unparseable balance makes rows unverifiable. That
  is safe, because the rows are flagged, but it adds work for the officer. Two compensating errors in one row would
  pass. That never happened here, but it cannot be ruled out.
- **S2-R5, phantom text:** after line removal, blurred, noisy and 150 dpi pages had 19-39 empty cells that received
  text (line fragments). Their effect on the balance check was not measured separately.
- **S2-R6, CPU use:** Tesseract's own threading was left at its default. Time per page on a loaded server may be
  higher than measured here.
- **S2-R7, low resolution:** at 100 dpi only 136/240 (unruled) and 149/240 (lines removed) tokens are correct.
  Rendering such an image at 300 dpi adds no information.

## Consequences for Week 2

1. `ingestion/ocr/` rasterises with pypdfium2 at `ocr_dpi` (300) in greyscale and runs Tesseract `--psm 6`. It floors
   confidence to an integer percent per word, and a cell's `confidence_pct` is the minimum over its words.
2. Before OCR it deskews (the D19 skew estimate), binarises adaptively and removes table lines. A page that still
   cannot be read is flagged, never guessed.
3. OCR rows go through the balance check (R-OCR-02) and the date check before they are accepted. A BREAK raises
   `BALANCE_BREAK` as for text rows. Pages with a token below 70, a break or a failed date check raise
   `LOW_OCR_CONFIDENCE` (CCR-001 Addendum D.2).
4. Normalisation stays strict. Indian digit grouping and exactly two decimals are required, so `11,50,35199` and
   `6,64,946,82` do not parse and become unverifiable rather than wrong. Whether to strip edge characters such as
   `|` and a trailing `,` before parsing is a Week 2 decision. It was not measured here.
5. If a page's embedded image is below 150 dpi, the page is flagged whatever the confidence (S2-R7). The rule is
   proposed, not measured as a detector.
6. OCR is budgeted per page (CCR-001 Addendum D.1), not inside the single 120 s child for the whole document.
7. `TesseractError` is logged by type only. Like every library ingestion uses, `pytesseract` joins `SILENCED_LOGGERS`,
   even though its records carried no document text here.
8. Tests reuse this spike's conditions as fixtures (T-OCR-01..05). The plausible-wrong-date case is kept as an `xfail`
   test with this spike as the reason.

## Time spent

About 3 hours: the script, three full runs of about 3-3.5 minutes each, and this write-up. The first run showed that
grid lines broke OCR, so the second added the line remover and the unruled layout. The third added the date check and
the per-condition flag table. A final rerun after a display-only change gave identical counts.
