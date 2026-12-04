# Spike S4: layout profiles for bank-statement tables

Owner: Hansika. Run: Fri 4 Dec 2026, dev container (WSL laptop). Code: `spikes/hansika/s4_bank_tables/run.py`
(throw-away, never imported by `src/`). Every number below is copied from that script's final run. The run is seeded:
the last two runs gave identical counts, and only the timings differed. Libraries: pdfplumber 0.11.11 (words, per the
S1 verdict), reportlab 5.1.2, Python 3.12.16. No new dependency. Money is integer paise throughout.

## Question

Does a layout-profile approach (design note section 8) extract transactions reliably from two synthetic layouts? Three
follow-up questions:

- Should a profile anchor columns to fixed x positions or to the header on each page?
- How should wrapped narrations be joined?
- When does the generic fallback accept a statement, and does it ever accept a wrong row?

## Method

- **Two profiled layouts**, each with its own profile:
  - **L1 `SYN_L1_GRID_V1`:** portrait, ruled grid, Helvetica 7.5 pt. Columns: Date, Narration, Chq./Ref.No., Value Dt,
    Withdrawal Amt., Deposit Amt., Closing Balance. Dates are `dd/mm/yyyy` and negative balances use a minus sign.
    The header repeats on every page. A dated `OPENING BALANCE` row starts the table, and a `STATEMENT SUMMARY` block
    after the last row holds the closing balance. Footer `Page x of y`.
  - **L2 `SYN_L2_DRCR_V1`:** landscape, unruled, Times 8.5 pt. Columns: Txn Date, Value Date, Description,
    Amount (INR), Dr/Cr, Balance (INR). Dates are `dd-Mon-yy`, and balances carry a `Cr`/`Dr` suffix (`Dr` is
    negative). An undated `OPENING BALANCE` line starts the table, `Balance B/F` and `Balance C/F` lines appear at page
    breaks, and a `CLOSING BALANCE` line ends it.
- **One unprofiled layout, L3**, for the generic fallback only: portrait, Courier 7.5 pt. Columns: Posting Date,
  Particulars, Debit, Credit, Balance. Dates are `dd.mm.yyyy`. The header appears on page 1 only, and the amount
  labels are short (`Debit`) over wide values.
- **Profile parser:**
  - It reads pdfplumber words and groups them into lines.
  - On each page it finds the header by the profile's exact labels and cuts the columns from the label positions.
    The cut between two columns is the right edge of a right-aligned label + 2 pt, otherwise the left edge of the next
    label - 2 pt. Each word goes to the column that contains its centre.
  - A dated line starts a row. An undated line with only narration text continues the last printed row.
  - Marker lines (opening, B/F, C/F, closing) and info rows (amount `0.00`) are not transactions.
  - Values are parsed strictly: Indian digit grouping, exactly two decimals, the profile's single date format.
  - Stage 7 runs on the extracted values: previous balance + credit - debit = balance, exact to the paisa.
- **Variants of the same parser:**
  - **fixed x:** the profile stores each column's x range from the base layout (3 pt tolerance) instead of reading the
    header;
  - **edge join:** a continuation is joined without a space when the previous line reached the narration column's
    right edge (within one character), on the assumption that the word was hard-broken there.
- **Generic fallback:**
  - **Header:** found by the longest run of words that is a known synonym (`withdrawal amt`, `particulars`,
    `amount inr`, ...). The first run clustered header words by x gaps instead, and refused all 11 L2 statements,
    because `Amount (INR)` and `Dr/Cr` are 6 pt apart.
  - **Date format:** it must be the only candidate format that parses every date cell, so dd/mm against mm/dd is never
    guessed (B3).
  - **Table end:** the table stops at a vertical gap of more than 2.5 line pitches.
  - **Acceptance:** only with no parse errors, an opening balance, zero balance breaks and, if a closing balance is
    printed and read, a matching one.
  - **Column modes:** tested with the profile's header cuts alone, and with right-edge alignment, where a word whose
    right edge lines up (within 3 pt) with a right-aligned label belongs to that column, however wide it is.
- **Statement variants:** base; all columns shifted +9 pt and +25 pt; narration column 60 pt narrower; one printed
  amount changed by Rs 1,000 (B8); one row deleted (B1).
- **Scoring:**
  - Every extracted row is compared with the generator's exact values: dates, direction, amount, balance, ref and
    narration.
  - Rows are aligned with `difflib`, so missing and extra rows are counted rather than shifting everything.
  - A row is a **substantive error** if anything other than narration whitespace differs.
  - A wrong, missing or extra row is **silent** if neither it nor the next row breaks the balance check.

## Fixtures

All generated in the script from obviously fake data:

- Seeded rows (seeds 1-5, 150 rows each) with mixed narrations: NEFT, UPI, IMPS, cash, cheque, ATM, reversal, empty,
  one long unbroken token, and long multi-line text. About 2 % of rows are zero-amount info rows.
- An overdraft statement (seed 6) whose balance crosses zero.
- The canonical scenarios A, B (three statements) and C from `synthetic.scenarios`.

That gives 11 statements per layout and variant. Account numbers are masked placeholders (`XXXXXXXX` + 4 digits).
Nothing binary is committed and no real document is used.

| Layout | pages | transactions | info rows | multi-line narrations | hard-broken long tokens | rows split across a page break | negative balances |
|---|---|---|---|---|---|---|---|
| L1 | 35 | 949 | 23 | 594 | 210 | 14 | 45 |
| L2 | 35 | 949 | 23 | 83 | 37 | 4 | 45 |

## Results

### 1. Profile parser

"Exact" means every field equals the generator's value. "Whitespace" means rows whose only difference is a space
inside a narration (see section 4). "Silent" means wrong, missing or extra rows that raise no balance break.

| Layout | Variant | Columns | truth rows | exact | substantive errors | whitespace | missing | extra | silent | breaks (expected) |
|---|---|---|---|---|---|---|---|---|---|---|
| L1 | base | header | 949 | 739 | 0 | 210 | 0 | 0 | 0 | 0 (0) |
| L1 | base | fixed x | 949 | 739 | 0 | 210 | 0 | 0 | 0 | 0 (0) |
| L1 | shifted +9 pt | header | 949 | 739 | 0 | 210 | 0 | 0 | 0 | 0 (0) |
| L1 | shifted +9 pt | fixed x | 949 | 739 | 0 | 210 | 0 | 0 | 0 | 0 (0) |
| L1 | shifted +25 pt | header | 949 | 739 | 0 | 210 | 0 | 0 | 0 | 0 (0) |
| L1 | shifted +25 pt | fixed x | 949 | 424 | 141 | 56 | 328 | 145 | **84** | 303 (0) |
| L1 | narration 60 pt narrower | header | 949 | 646 | 0 | 303 | 0 | 0 | 0 | 0 (0) |
| L1 | one amount tampered | header | 925 | 715 | 0 | 210 | 0 | 0 | 0 | 8 (8) |
| L1 | one row deleted | header | 917 | 710 | 0 | 207 | 0 | 0 | 0 | 8 (8) |
| L2 | base | header | 949 | 912 | 0 | 37 | 0 | 0 | 0 | 0 (0) |
| L2 | base | fixed x | 949 | 912 | 0 | 37 | 0 | 0 | 0 | 0 (0) |
| L2 | shifted +9 pt | header | 949 | 912 | 0 | 37 | 0 | 0 | 0 | 0 (0) |
| L2 | shifted +9 pt | fixed x | 949 | 912 | 0 | 37 | 0 | 0 | 0 | 0 (0) |
| L2 | shifted +25 pt | header | 949 | 912 | 0 | 37 | 0 | 0 | 0 | 0 (0) |
| L2 | shifted +25 pt | fixed x | 949 | 0 | 0 | 0 | 949 | 0 | 0 | 0 (0) |
| L2 | narration 60 pt narrower | header | 949 | 912 | 0 | 37 | 0 | 0 | 0 | 0 (0) |
| L2 | one amount tampered | header | 925 | 888 | 0 | 37 | 0 | 0 | 0 | 8 (8) |
| L2 | one row deleted | header | 917 | 880 | 0 | 37 | 0 | 0 | 0 | 8 (8) |

The tampered and deleted variants use the 8 statements that are long enough for the change (the scenario statements
are too short). The other variants use all 11.

**What else was right with header columns, in every variant:**

- the opening and closing balances (11/11, or 8/8 for the shorter variants);
- the 23 printed info rows, all skipped as transactions;
- no parse errors;
- the account number and statement period, read from the header block (11/11 per layout);
- L2's 48 B/F and C/F lines, all equal to the running balance (0 mismatches).

**What fixed x did at +25 pt:**

- **L1:** 378 parse errors, including 184 lines with a missing or unparseable balance. It assigned the wrong
  direction on 112 rows, and **84 wrong, missing or extra rows passed the balance check**.
- **L2:** every balance fell outside its column, so no row was extracted.

Time: 66-104 ms a page, median per variant, including pdfplumber word extraction.

### 2. Profile matching

On page 1, a profile matches when the bank line and every header label are both found. Each document matched only its
own profile: L1 matched `SYN_L1_GRID_V1`, and L2 matched `SYN_L2_DRCR_V1`. L3 matched neither, and neither did any
document against the other profile (bank line and header both absent).

### 3. Generic fallback

| Layout | Variant | Amount columns | docs | accepted | refused: reason (docs) | rows in accepted docs | exact | substantive (silent) | whitespace | closing found and equal |
|---|---|---|---|---|---|---|---|---|---|---|
| L1 | base | header cuts | 11 | 9 | ambiguous date format (2) | 901 | 703 | 0 (0) | 198 | 0/9 |
| L1 | base | cuts + alignment | 11 | 9 | ambiguous date format (2) | 901 | 703 | 0 (0) | 198 | 0/9 |
| L2 | base | header cuts | 11 | 11 | - | 949 | 912 | 0 (0) | 37 | 11/11 |
| L2 | base | cuts + alignment | 11 | 11 | - | 949 | 912 | 0 (0) | 37 | 11/11 |
| L3 | base | header cuts | 11 | 3 | parse errors (6), ambiguous date format (2) | 24 | 24 | 0 (0) | 0 | 3/3 |
| L3 | base | cuts + alignment | 11 | 9 | ambiguous date format (2) | 901 | 864 | 0 (0) | 37 | 9/9 |
| L3 | one amount tampered | cuts + alignment | 8 | 0 | balance break (6), ambiguous date format (2) | 0 | - | - | - | - |
| L3 | one row deleted | cuts + alignment | 8 | 0 | balance break (6), ambiguous date format (2) | 0 | - | - | - | - |
| L3, `dd/mm/yyyy`, every day <= 12 | base | either | 3 | 0 | ambiguous date format (3) | 0 | - | - | - | - |

Notes on the refusals:

- **Ambiguous dates:** the two "ambiguous date format" refusals per layout are scenarios A and C. Every date cell in
  them falls on day 01, 05 or 10, so dd/mm and mm/dd both parse every date. Refusing them is the intended B3 behaviour.
  The header block's statement period ends on day 31, but the generic parser does not read the header block.
- **Short labels on L3:** with header cuts alone, the 6 parse-error refusals had 264 lines where wide amounts under
  the short `Debit`/`Credit` labels fell into the narration column ("both or neither amount column"), and 93
  continuation lines with no row to join.
- **Tampering on L3:** with header cuts, the tampered and deleted statements were also refused for parse errors (not
  shown).
- **L1 closing balance:** the generic parser never read it (0/9), because the table-end gap rule skips the summary
  block.

### 4. Narration joins (base statements, profile parser, header columns)

| Layout | Join rule | narrations | exact | space inserted inside a word | space lost between words |
|---|---|---|---|---|---|
| L1 | one space | 949 | 739 | 210 | 0 |
| L1 | edge | 949 | 866 | 0 | 83 |
| L2 | one space | 949 | 912 | 37 | 0 |
| L2 | edge | 949 | 949 | 0 | 0 |

Examples (synthetic):

- One-space join: `.../SYN-SHOP-029/OFFICE PANTRY` -> `.../SYN-SHOP-029/OFFI CE PANTRY`. The token was hard-broken at
  the column edge.
- Edge join: `REVERSAL OF FAILED TXN` -> `REVERSAL OFFAILED TXN`. A normal wrap happened to end within one character
  of the edge.

The narrower narration column on L1 gives 303 whitespace-only rows with the one-space join and 224 with the edge join.

### 5. Long statement (profile parser, 2,948 transactions)

| Layout | pages | exact | whitespace only | substantive errors | total | per page |
|---|---|---|---|---|---|---|
| L1 | 83 | 2,294 | 654 | 0 | 10.1 s | 122 ms |
| L2 | 89 | 2,791 | 157 | 0 | 9.8 s | 111 ms |

## Verdict

**The layout-profile approach works on both layouts when columns are anchored to the header on each page.** Across 2
layouts x 6 variants (11 statements each, 8 for the tampered and deleted variants), it produced **0 substantive errors
and 0 silent errors**. It found every expected
balance break: 8/8 tampered amounts and 8/8 deleted rows per layout. The opening and closing balances, info rows,
account, period and B/F/C/F lines were also all correct (section 1).

The remaining design questions resolve as follows:

- **Anchor columns to the header, never to stored x positions.** Fixed x anchors survived a 9 pt shift. At 25 pt they
  produced 84 silent wrong rows on L1 and nothing at all on L2. A profile therefore stores header **labels** and
  alignment, not coordinates. The design note's "x-anchor tolerance" is dropped.
- **Join continuation lines with one space (B18 as designed).** Neither rule is exact. The one-space join inserts a
  space into hard-broken tokens (210 of 949 narrations on L1, 37 on L2). The edge join fixes those, but deletes real
  spaces (83 on L1). A wrongly inserted space never merges two words, and it is what the page visibly shows.
  Counterparty matching must not depend on these spaces: `party_key` is built from a whitespace-free form (Week 2
  normalisation).
- **Continuation lines belong to the last printed row**, whether a transaction or an info row. This holds across page
  breaks, footers, repeated headers and B/F/C/F lines. The first run attached an info row's wrapped text to the
  transaction before it.
- **The generic fallback is safe but narrow.** No accepted generic parse contained a wrong row: 0 substantive and
  0 silent errors over 2,751 accepted rows with right-edge alignment (901 L1 + 949 L2 + 901 L3). Two refinements are needed:
  - **Right-edge alignment for right-aligned columns.** Without it, L3 was refused 6 times; with it, 9/11 statements
    were accepted.
  - **Header labels by longest synonym match**, not gap clustering (gap clustering refused all of L2 in the first
    run).
- **Dates:** the fallback correctly refuses statements whose dates are all ambiguous between dd/mm and mm/dd. That
  includes the canonical scenarios A and C.

**Speed is not a constraint.** Words plus assembly take 111-122 ms a page (83 pages in 10.1 s).

S4 raises no contract question. `BankStatement.layout_profile_id` carries the profile id (`GENERIC` for the
fallback), and every other finding here is ingestion-internal.

## Risks

- **S4-R1, synthetic layouts:** I designed all three layouts. Real statements have centred or multi-line headers,
  merged cells, `CR`/`DR` inside the amount cell, layouts that change mid-document, and scans (S2). The J2 gate blocks
  measuring real statements, and Week 2 claims support only for the rendered layouts (at most three).
- **S4-R2, tampering behind "unsupported layout":** in a layout without a profile, a tampered or truncated statement is
  refused for its balance break (6/6 each), so the tamper evidence ends up as `E-ING-004`. Its current message ("The
  layout of this document is not supported yet") would mislead the officer.
- **S4-R3, exact labels:** a bank that renames one label (for example `Withdrawal Amt.` to `Withdrawals`) stops
  matching its profile. The generic fallback then takes over, and it accepts only a balance-clean parse.
- **S4-R4, generic table end:** the gap rule ignored L1's summary block, so the generic closing-balance check never ran
  on L1 (0/9). If rows were ever printed after a large gap, they would be ignored, and the closing check is the only
  thing that would notice.
- **S4-R5, ambiguous dates:** short statements printed early in a month may contain no day above 12. The generic
  fallback refuses them, while a profile (declared format) reads them. Reading the statement period from the header
  block could resolve some of these cases (scenarios A and C print 31/03/2026 there), but that was not measured.
- **S4-R6, locale:** `dd-Mon-yy` parsing uses English month abbreviations from `strptime` and assumes the C locale.
  Week 2 should use an explicit month table.

## Consequences for Week 2

1. `parsers/bank/` profiles are data with these fields:
   - `profile_id` and `version`;
   - the bank-line pattern, and the exact header labels with the role of each;
   - one date format;
   - `amount_style` and `balance_style`;
   - patterns for the opening, B/F, C/F and closing lines, the summary and the footer;
   - **no x coordinates**.

   Columns are cut from the header found on each page, with right-edge alignment for right-aligned roles. The full
   field list is in the proposed schema section below.
2. Continuation lines attach to the last printed row and are joined with one space (B18). Info rows (`0.00`) are not
   transactions and are kept as R evidence (B27). B/F and C/F lines are checked against the running balance and are
   not transactions.
3. Generic fallback:
   - labels by longest synonym match, plus right-edge alignment;
   - the date format must be the only candidate that parses every date cell, otherwise refuse (B3);
   - accept only with zero parse errors, an opening balance, zero breaks and a matching closing balance when one is
     read;
   - `layout_profile_id = "GENERIC"`.
4. `E-ING-004` (design note section 6) keeps the refusal, but its log and document status say *why*: "no header", "date
   format ambiguous", "parse errors" or "balance breaks at rows ...". The officer message for a balance-break refusal
   says the statement could not be verified, not that the layout is unsupported (S4-R2). This changes ingestion's own
   catalogue text, not a contract.
5. `party_key` and `narration_norm` are built from a whitespace-insensitive form, so `OFFI CE` and `OFFICE` match.
   Sathwik is told this as the consumer, but nothing in the contract changes.
6. Week 2 moves the spike renderers for L1 and L2 to `synthetic/renderers/` (README), with the same variants as
   T-BNK fixtures. The tampered and deleted cases become T-BAL tests, and the ambiguous-date case becomes a T-BNK test
   for B3.

## Proposed `BankLayoutProfile` schema (Fri 4 Dec 2026)

A `BankLayoutProfile` is ingestion-internal data, not a contract: one versioned file per layout, loaded and validated
once at start-up. Week 2 validates it with a frozen pydantic model with `extra="forbid"` inside `parsers/bank/`. A
bad profile is a start-up configuration error, never something a document can cause. The "S4" column says whether
the spike exercised the field (**yes**) or whether it is carried over from the design note without measurement
(**design**).

| Field | Type | Meaning | S4 |
|---|---|---|---|
| `profile_id` | `str`, `^[A-Z0-9_]+_V[0-9]+$` | e.g. `SYN_L1_GRID_V1`, written to `BankStatement.layout_profile_id`; `GENERIC` is reserved for the fallback | yes |
| `version` | `int >= 1` | bumped on any change; logged with each parse | yes |
| `match.bank_line` | regex, anchored | must match a line on page 1 | yes (no cross-match, L3 matched nothing) |
| `match.ifsc_prefix` | regex or `null` | optional extra page-1 check | design |
| `columns` | ordered list of `{role, label, align}` | `role` in `date, value_date, narration, ref, debit, credit, amount, drcr, balance`; `label` is the exact header text; `align` is `left` or `right`. **No x coordinates:** columns are cut from the header found on each page | yes (fixed x: 84 silent wrong rows at +25 pt) |
| `repeated_header` | `bool` | `true`: every page must show the header; `false`: a page without one reuses the previous page's columns | yes (`true`); `false` only via the generic parser on L3 |
| `date_format` | one format string | exactly one format per profile, never a list to choose from (B3); month names from an explicit English table, not the locale (S4-R6) | yes (`%d/%m/%Y`, `%d-%b-%y`) |
| `amount_style` | `TWO_COLUMN` \| `ONE_COLUMN_DRCR` \| `ONE_COLUMN_SIGNED` | where the direction comes from | yes for the first two; `ONE_COLUMN_SIGNED` design |
| `direction_from_balance` | `bool`, default `false` | only for a `ONE_COLUMN_*` row with no marker (B11); recorded on the row when used | design |
| `balance_style` | `sign` \| `suffix` \| `parentheses` | how a negative balance is printed (B7) | yes for `sign` (`-`) and `suffix` (`Cr`/`Dr`); `parentheses` design |
| `markers.opening` / `bf` / `cf` / `closing` | regex or `null` each | text of a line that carries a balance and no amount; not a transaction. `bf`/`cf` are checked against the running balance | yes (48/48 B/F and C/F lines consistent) |
| `summary.start` and `summary.closing_line` | regex or `null`; `closing_line` has one capture group | after `start`, table rows end; the closing balance is read from `closing_line` | yes (L1, 11/11 closing) |
| `footer` | regex on the whole line | skipped wherever it appears | yes |
| `header_block.account` and `header_block.period` | regex with capture groups | masked account number and statement period, read above the table header on page 1 | yes (11/11 per layout) |
| `currency_markers` | list of `str` | anything outside INR, Rs. and ₹ in the header or amount columns raises `E-ING-007` (B6) | design |

Fixed rules in code, not per profile, all exercised in S4:

- Amounts use Indian grouping or none, with exactly two decimals and no float anywhere. `1,23,456.78` is
  `12345678` paise. Any other shape does not parse (B23).
- An amount of `0.00` is an info row, not a transaction (B27).
- A continuation line joins the last printed row with one space (B18).
- Stage 7 is exact to the paisa.

The regexes are ours but run on untrusted text. They are anchored and have no nested quantifiers. A Week 2
profile-loading test will reject any pattern that is not (PLANNED).

Example (L2 profile, the spike's values):

```yaml
profile_id: SYN_L2_DRCR_V1
version: 1
match:
  bank_line: '^SYNTHETIC BANK TWO - STATEMENT OF ACCOUNT'
  ifsc_prefix: null
columns:
  - {role: date,       label: 'Txn Date',      align: left}
  - {role: value_date, label: 'Value Date',    align: left}
  - {role: narration,  label: 'Description',   align: left}
  - {role: amount,     label: 'Amount (INR)',  align: right}
  - {role: drcr,       label: 'Dr/Cr',         align: left}
  - {role: balance,    label: 'Balance (INR)', align: right}
repeated_header: true
date_format: '%d-%b-%y'
amount_style: ONE_COLUMN_DRCR
direction_from_balance: false
balance_style: suffix
markers: {opening: '^OPENING BALANCE$', bf: '^Balance B/F$', cf: '^Balance C/F$', closing: '^CLOSING BALANCE$'}
summary: {start: null, closing_line: null}
footer: '^Page \d+ of \d+$'
header_block: {account: 'Account No : (X{4,}\d{4})', period: 'Statement Period : (\S+) to (\S+)'}
currency_markers: ['INR', 'Rs.', '₹']
```

## Time spent

About 3.5 hours: the script, four runs and this write-up. Fixes along the way:

- The first run found three faults in my own parser. Gap clustering broke L2's header. Short labels over wide values
  broke the L3 columns. An info row's wrapped text attached to the previous transaction. The first run also showed
  that the overdraft fixture never went negative.
- The second run showed that the edge join's right-edge estimate was being pushed out by the summary lines.
- The third run added the silent-error count.

The last two runs gave identical counts. While reading the S2 fixture for reuse, I also found that the S2 balance
check did not restart at statement boundaries. That is corrected in its own commit, and S2's numbers did not change.
