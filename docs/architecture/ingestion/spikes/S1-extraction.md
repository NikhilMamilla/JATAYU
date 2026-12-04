# Spike S1: extraction library

Owner: Hansika. Run: Thu 3 Dec 2026, dev container (WSL laptop). Code: `spikes/hansika/s1_extraction/run.py`
(throw-away, never imported by `src/`). Every number below is copied from that script's output; nothing is estimated
unless marked **computed**.

Libraries: pdfplumber 0.11.11 (on pdfminer.six 20260107), pypdf 7.2.0, pypdfium2 5.15.2, reportlab 5.1.2,
Pillow 13.0.0, Python 3.12.16. All three PDF libraries are already declared in `pyproject.toml`; S1 needs no new
dependency.

## Question

1. Is pdfplumber enough for text, per-character attributes (font, size, fill colour, render mode) and tables?
2. What should the two PROVISIONAL caps be: `max_pdf_objects` (200,000) and `max_decompressed_stream_bytes`
   (100 MiB, i.e. 104,857,600 B)?

## Method

- Text and tables: 240 transaction rows (scenario A of the synthetic generator, seeds 1-10, integer paise) rendered
  twice with reportlab, once as a ruled table and once unruled (6 pages each). Ground truth is the generator's own
  `(date, debit, credit, balance)` per row; a row counts only if all four values match exactly.
- Attributes: one page with ten hidden-text tricks (table in section 3), read through pdfplumber chars, pypdf text,
  pypdfium2 text and pypdfium2 page objects.
- Rotation, broken encoding, scan pages: one fixture each (sections 4 and 5).
- Cost: a 300-page statement (`max_pages`), object floods and Flate bombs, each parsed in a child process with the
  real limits (`RLIMIT_AS` = `parse_memory_bytes` = 2 GiB, timeout = `parse_timeout_s` = 120 s). Peak memory is the
  child's own `VmHWM`.
- Logging: three corrupt files carrying a canary string, with a capture handler on the root logger at DEBUG.

## Fixtures

All generated in a temporary directory at run time and deleted afterwards; nothing is committed. Synthetic bank data
from `synthetic/scenarios/clean.py`; other text is obviously fake ("SYN-ACCT-0001", "SCAN FAKE ROW 01",
"SYNCANARY-LOG-LEAK-7731"). No real names, numbers or documents.

## Results

### 1. Text (date and amount tokens found, 240 rows)

| Library | ruled | unruled | ms, 6 pages |
|---|---|---|---|
| pdfplumber `extract_text` | 720/720 | 720/720 | 415 |
| pypdf `extract_text` | 720/720 | 720/720 | 67 |
| pypdfium2 `get_text_range` | 720/720 | 720/720 | 7 |

### 2. Table rows (exact matches out of 240)

| Method | ruled | unruled |
|---|---|---|
| pdfplumber `extract_tables`, lines strategy (default) | 240 | **0** (no table found) |
| pdfplumber `extract_tables`, text strategy | 240 | 240 |
| pdfplumber words + columns from the header words' right edges (layout profile) | 240 | 240 |

No method emitted a spurious row. Caveat: single-line narrations and one layout only; wrapped narrations and a second
layout are spike S4.

### 3. Hidden-text exposure (one page, ten tricks)

Every library returns **all ten** hidden strings as ordinary text (pypdf, pypdfium2 and pdfplumber: 10/10). The
question is only whether the signal is exposed.

pdfplumber char keys: `adv, bottom, doctop, fontname, height, matrix, mcid, ncs, non_stroking_color, object_type,
page_number, size, stroking_color, tag, text, top, upright, width, x0, x1, y0, y1`.

| Trick | pdfplumber exposes it? | pypdfium2 page objects expose it? |
|---|---|---|
| T02 white fill | yes, `non_stroking_color` (1.0, 1.0, 1.0) | yes, fill (255, 255, 255, 255) |
| T03 fill 0.97 grey | yes, (0.97, 0.97, 0.97) | yes, (247, 247, 247, 255) |
| T04 render mode 3 (invisible) | **no**: no key differs from the control | **yes**: render mode 3 |
| T05 0.5 pt font | yes, `size` 0.5 | yes, bbox height 0 |
| T06 outside the MediaBox | yes, `x0` = -400 | yes, bbox (-400, 629, -255, 637) |
| T07 covered by a later white rectangle | **no**: chars and rects are separate lists with no drawing order | **yes**: text at z 6, white filled path at z 7 over it |
| T08 outside the clip path | **no**: no clip information | **yes**: clip bbox (0, 0, 10, 10), text at y 569-577 |
| T09 horizontal scaling 1 % | yes, char `width` 0.061 pt vs 6.11 pt | yes, bbox width 1 pt for 26 chars |
| T10 yellow text on a yellow rectangle | colour yes; background only by geometry (rect listed, order not) | yes, path z 10 under text z 11, both (255, 255, 0) |

### 4. Rotation and broken encoding

| Fixture | pdfplumber | pypdf | pypdfium2 | Note |
|---|---|---|---|---|
| Upright page with `/Rotate 90` | found | found | found | pdfplumber `rotation` = 90 |
| Text drawn rotated 90 degrees inside the content stream | **NOT found** by `extract_text` | found | found | all 28 chars `upright` = False |
| TrueType subset with `/ToUnicode` removed | found | found | found | **fixture did not reproduce a broken encoding**: pdfminer decoded through the embedded font's own cmap (0 `(cid:` tokens) |

### 5. Scan pages (no text layer), A4

| Raster | pdfplumber chars | largest decoded stream | pypdf `get_data()` |
|---|---|---|---|
| 300 dpi grey | 0 | 8,700,867 B | ok |
| 300 dpi RGB | 0 | 26,102,601 B | ok |
| 600 dpi grey | 0 | 34,803,468 B | ok |
| 600 dpi RGB | 0 | **104,410,404 B** | **`LimitReachedError`** (pypdf's own 75,000,000 B cap) |

A text-less page is detected reliably (0 chars on all four). pypdfium2 renders the 300 and 600 dpi RGB sources at
300 dpi in 363 ms / 362 ms, peak 102 MiB each.

### 6. 300-page statement (12,000 rows, 0.6 MiB file, 605 objects, largest decoded stream 9,921 B)

| Task | ms (final run) | peak MiB |
|---|---|---|
| pdfplumber `extract_words` | 19,368 | 47 |
| pdfplumber `extract_words` + `extract_tables` | 33,150 | 48 |
| pdfplumber `extract_text`, `page.flush_cache()` after each page | 25,481 | **1,249** |
| pdfplumber `extract_text`, `page.close()` after each page | 22,323 | **47** |
| pypdf `extract_text` | 3,120 | 75 |
| pypdfium2 `get_text_range` | 571 | 27 |

Run-to-run spread on the same laptop: pdfplumber words + tables took 73,496 / 60,747 / 30,833 / 33,150 ms over four
runs (load from other processes), so **26 % to 61 % of `parse_timeout_s`**. pypdfium2 text took 531 to 1,648 ms.
A separate check (same container) showed pdfplumber `extract_text` with no cache release at all reaching 1,805,168 KiB
(1.72 GiB) peak by page 300, close to the 2 GiB child limit.

### 7. Object floods (classic xref table)

| Objects | file | pdfplumber | pypdf | pypdfium2 |
|---|---|---|---|---|
| 10,000 | 0.5 MiB | ok, 588 ms, 42 MiB | ok, 911 ms, 75 MiB | ok, 291 ms, 27 MiB |
| 200,000 | 10.5 MiB | ok, 2,580 ms, 116 MiB | `LimitReachedError` (max array element count) | ok, 397 ms, 46 MiB |
| 500,000 | 26.5 MiB | ok, 6,766 ms, 227 MiB | `LimitReachedError` (same) | ok, 470 ms, 80 MiB |

pypdf's refusal is on the fixture's one large array, not on the object count itself. The 500,000-object file
(26.5 MiB) is already over `max_file_bytes` (25 MiB); with a classic xref table about 470,000 objects fit in 25 MiB
(computed). Object streams can pack more objects into fewer bytes; **not measured**.

### 8. Flate bombs (one content stream of spaces)

| Decoded | file stream | pdfplumber | pypdf | pypdfium2 |
|---|---|---|---|---|
| 50 MiB | 50,977 B | ok, 140 MiB peak | ok, 0 chars | ok, 124 MiB peak |
| 200 MiB | 203,849 B | ok, **440 MiB** peak | ok, 0 chars | ok, 426 MiB peak |
| 1 GiB | 1,043,646 B | `PdfminerException`, 1,065 MiB peak | ok, **0 chars, no error** | **crash, SIGABRT (exit -6)**, 1,049 MiB peak |

A 1 MB file takes both real parsers to the memory limit. pypdf silently returns empty text when a stream exceeds its
75,000,000 B cap.

### 9. Library logging on corrupt input

| Input | pdfplumber (pdfminer) | pypdf | pypdfium2 |
|---|---|---|---|
| Garbage inside a content stream | 587 records, 0 at WARNING+, **canary in a record** | 2 WARNING, no canary | none |
| xref removed | 336 records, 0 at WARNING+, **canary in a record** | 1 WARNING, no canary | none |
| Truncated at 60 % | 235 records, 0 at WARNING+, no canary | 1 WARNING, no canary | none |

## Verdict

**pdfplumber is enough for text, words with position, font, size and fill colour, and tables, but not for hidden-text
detection.** It extracted 720/720 tokens and 240/240 rows on both layouts. It does not expose text render mode,
drawing order or clip paths, so tricks T04, T07 and T08 are invisible to it. pypdfium2 page objects expose all three,
extract text 34 to 59 times faster than pdfplumber here (571 ms vs 19,368 ms for 300 pages; 7 ms vs 415 ms for 6), and are already a declared dependency.

Library split for Week 2 (no new dependency):
- **pypdf**: validation and decryption only (as today). Never for content text, because it silently returns empty
  text above its 75,000,000 B cap.
- **pdfplumber**: words with bbox, font, size and colour; table rows through a layout profile (words + header column
  positions), with `extract_tables` text strategy as the fallback.
- **pypdfium2**: page rasters for OCR (S2), and page objects (render mode, z-order, clip, fill) for the hidden-text
  scan (S3).

Caps (proposals to Nikhil, CCR-001 Addendum B, for `config/app.yaml` `ingestion:` F-16; **both ACCEPTED**, see
Addendum B.6):
- `max_decompressed_stream_bytes` = **134,217,728 (128 MiB)**, applied to **every** stream the pre-scan decodes, not
  only content streams. The largest legitimate stream measured is an A4 600 dpi RGB page image at 104,410,404 B. The
  provisional 100 MiB is only 447,196 B (0.4 %) above it. 200 MiB bombs already cost 440 MiB in pdfminer and 1 GiB
  bombs reach the 2 GiB limit, so the cap must sit well below 1 GiB. 128 MiB admits the measured page with 28 %
  headroom.
- `max_pdf_objects` = **200,000** (keep). The 300-page statement has 605 objects; 200,000 objects cost 2.6 s and
  116 MiB in pdfplumber and 0.4 s in pypdfium2, well inside both limits.

## Risks

- **S1-R1, timeout margin:** 300 dense pages through pdfplumber words + tables took 31-73 s on this laptop, up to 61 %
  of the 120 s budget. A slower host or a denser layout could hit `E-ING-001` on a legitimate statement.
- **S1-R2, memory per page:** `flush_cache()` alone leaks the text map per page (1,249 MiB at 300 pages). Forgetting
  `page.close()` in one code path puts a legitimate document near `E-ING-002`.
- **S1-R3, content leaks into logs:** pdfminer DEBUG records contain document text (canary found). The `pdfminer`
  logger is not in `SILENCED_LOGGERS` yet, because no `src/` module imports pdfplumber today.
- **S1-R4, broken encodings not covered:** the no-`/ToUnicode` fixture decoded correctly, so the "page needs OCR
  because the text layer is garbage" rule (T-EXT-04) is still untested.
- **S1-R5, rotated content:** pdfplumber `extract_text` drops text drawn rotated in the content stream. Its chars
  are still present with `upright` = False.
- **S1-R6, crash, not a clean code:** without the pre-scan cap, a 1 GiB bomb kills pypdfium2 with SIGABRT
  (`E-ING-003`) instead of the intended `E-ING-005`.
- **S1-R7, synthetic only:** all layouts, fonts and scans are reportlab output. Real producers (bank portals,
  scanners, Tally exports) may have far larger content or font streams than 9,921 B.

## Consequences for Week 2

1. Parsers call `page.close()` after every page, never only `flush_cache()`. A slow-marked test parses the 300-page
   fixture in the child and asserts peak memory below 256 MiB.
2. The commit that first imports pdfplumber in `src/` adds `"pdfminer"` and `"pdfplumber"` to `SILENCED_LOGGERS`,
   with a T-VAL-16-style canary test.
3. Bank-statement rows come from words + layout profile (S4 decides the profile format); the default lines strategy
   is never relied on.
4. Words with `upright` = False are handled explicitly (rotate or flag the page for OCR). T-EXT-03 includes text drawn
   rotated in the content.
5. T-EXT-04 needs a Type3 or custom-`/Differences` font fixture; until then the cid/garbage rule is unproven.
6. A page with 0 chars goes to OCR (measured reliable). Rasters come from pypdfium2 at `ocr_dpi`.
7. Pre-scan in the child, before any library parses: read the object count from the xref/trailer and decode every
   Flate stream with a streaming decoder bounded by `max_decompressed_stream_bytes` (as `largest_decoded_stream` in
   the spike does, with `max_length`). Breach → `E-ING-005`. The cap is per stream, not per document: a 300-page
   300 dpi RGB scan totals about 7.8 GB decoded (computed: 300 × 26,102,601 B) and is legitimate.
8. The hidden-text scan (S3) is built on pypdfium2 page objects; pdfplumber colour and size are cross-checks only.
9. Record parse time per document. If production-like statements exceed 50 % of `parse_timeout_s`, switch the bank
   parser to words only (19.4 s vs 33.2 s here) before raising the timeout.

## Time spent

About 2.5 hours: script, five runs (three to fix my own measurement bugs: memory read in the parent, a decoder that
skipped filter arrays, KiB/MiB labels), two side checks (pdfplumber cache release, pypdf limit location) and this
write-up.
