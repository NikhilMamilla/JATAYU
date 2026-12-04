# Hansika's spikes (ingestion)

Owner: Hansika. Spike code is throw-away: it is never imported by `src/`, is excluded from coverage, and may be
deleted after Week 1. Each spike's verdict lives in `docs/architecture/ingestion/spikes/S<n>-<name>.md` (question,
method, fixtures, results table with measured numbers, verdict, risks, consequences for Week 2, time spent). All
fixtures are generated in code with reportlab and Pillow from obviously fake data; no real documents, no committed
binaries, inert payloads only. Status on Fri 4 Dec 2026: **S1, S2, S3 and S4 done**; S5 deferred to Week 2 (reason in
`docs/architecture/ingestion/STATUS.md`).

| Spike | Folder | Question | Priority | Status |
|---|---|---|---|---|
| S1 | `s1_extraction/` | Is pdfplumber enough for text, per-character attributes and tables? Proposes `max_pdf_objects` / `max_decompressed_stream_bytes` | P0 | DONE (Thu 3 Dec), verdict `S1-extraction.md` |
| S3 | `s3_hidden_text/` | Which hidden-text and injection tricks can we detect, with what rule, and how many false positives? | P0 | DONE (Thu 3 Dec), verdict `S3-hidden-text.md` |
| S2 | `s2_ocr/` | How reliable is OCR on amounts, and is confidence 70 a safe threshold? | P1 | DONE (Thu 3 Dec), verdict `S2-ocr.md` |
| S4 | `s4_bank_tables/` | Does a layout-profile approach extract transactions reliably from two synthetic layouts? | P1 | DONE (Fri 4 Dec), verdict `S4-bank-tables.md` |
| S5 | `s5_tamper/` | Which cheap metadata signals suggest editing, and what is the false-positive rate? | P2 | DEFERRED to Week 2 (Fri 4 Dec), reason in STATUS |

How to run a spike (inside the dev container, from the repository root):

```
docker compose -f docker/docker-compose.yml run --rm dev python spikes/hansika/s1_extraction/run.py
```

Replace `s1_extraction` with the spike's folder. Each `run.py` prints its results table; the numbers in the verdict
file are copied from that output, never estimated.
