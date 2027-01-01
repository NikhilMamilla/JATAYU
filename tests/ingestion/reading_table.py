"""Which made-up files the app reads, which it refuses, and what it says: `docs/results/reading_table.md`.

    python -m tests.ingestion.reading_table docs/results/reading_table.md "$(git rev-parse HEAD)"

Every file goes through the real upload service, the real worker and the real API (`Desk`, as in the API tests). The
outcome is what came back; nothing here says what it should be. The files are drawn by the generators that exist
already, and none is kept. Needs the development container; takes some minutes."""

from __future__ import annotations

import contextlib
import io
import json
import random
import re
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple
from unittest import mock

from benchmarks.independent import documents as benchmark
from PIL import Image
from pypdf import PdfReader, PdfWriter
from synthetic.demo import _itr_pdf, demo_bundle
from synthetic.lab import make as lab
from synthetic.renderers.gst_return_public import render_gst_return_public
from synthetic.scenarios import build_scenario_a
from tests.api.test_changed_row_blocks import BUSINESS, Desk
from tests.ingestion.parsers import bank_styles
from tests.ingestion.parsers.test_bank_pages import _count, _numbered_lab, _pages, _pictures
from tests.ingestion.parsers.test_bank_profiles import S4

from saakshya.contracts.enums import AgentName
from saakshya.ingestion.upload.errors import UploadError
from saakshya.ingestion.validate.limits import IngestLimits

ROOT = Path(__file__).resolve().parents[2]
NAMES = {
    "LOAN_APPLICATION": "loan application",
    "KYC": "KYC record",
    "UDYAM": "Udyam certificate",
    "FINANCIAL_STATEMENTS": "financial statements",
    "BUREAU_REPORT": "credit bureau report",
    "GST_RETURN_3B": "GST return (GSTR-3B)",
}


class Paper(NamedTuple):
    label: str
    slot: str
    pdf: bytes
    drawn: int | None = None
    """How many rows the whole statement was drawn with."""


def _encrypted(pdf: bytes) -> bytes:
    writer, out = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf))), io.BytesIO()
    writer.encrypt("synthetic", algorithm="AES-256")
    writer.write(out)
    return out.getvalue()


def _png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (400, 300), "white").save(out, "PNG")
    return out.getvalue()


def _layout(name: str) -> tuple[bytes, int]:
    made = S4.make_statement(7, 150)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "statement.pdf"
        S4.render(path, made, getattr(S4, name))
        return path.read_bytes(), sum(isinstance(r, S4.Txn) for r in made.rows)


def groups() -> Iterator[tuple[str, str, list[list[Paper]]]]:
    """`(heading, sentence below it, cases)`; each case is a loan case of its own with these files."""
    with mock.patch.object(lab, "_statement", wraps=lab._statement) as spy:
        files = {f.slot: f.pdf for f in lab.make(lab.Choice("none", business=BUSINESS))[0]}
    lab_rows = len(spy.call_args.args[1])
    bank, l1 = "BANK_STATEMENT", _layout("L1")
    c2 = benchmark._steady("C2", 5_00_000_00)
    c2_pdf = benchmark.bank_statement(
        benchmark.Statement(benchmark.case_c2().business.name, c2, 6_00_000_00)
    )
    yield (
        "Bank statements that should be read",
        "",
        [
            [Paper("layout L1", bank, *l1)],
            [Paper("layout L2", bank, *_layout("L2"))],
            [Paper("layout L3", bank, *_layout("L3"))],
            [Paper("layout C2", bank, c2_pdf, len(c2))],
            [Paper("lab statement", bank, files[bank], lab_rows)],
            *(
                [
                    Paper(
                        f"bank style `{style.name}`",
                        bank,
                        bank_styles.render(style, bank_styles.transactions(40)),
                        40,
                    )
                ]
                for style in bank_styles.STYLES
            ),
        ],
    )
    yield (
        "Bank statements that should be refused, or read with a warning",
        "",
        [
            [Paper("every page a picture (lab)", bank, _pictures(files[bank]), lab_rows)],
            [Paper("only page 2 a picture (lab)", bank, _pictures(files[bank], [1]), lab_rows)],
            [Paper("protected with a password (lab)", bank, _encrypted(files[bank]))],
            [Paper("last page missing (layout L1; that page holds no rows)", bank, _pages(l1[0], range(_count(l1[0]) - 1)), l1[1])],
            [Paper("page 2 missing (lab, with page numbers added)", bank, _pages(_numbered_lab(), [i for i in range(_count(_numbered_lab())) if i != 1]), lab_rows)],
            [Paper("5,000 random bytes, named .pdf", bank, random.Random(6).randbytes(5_000))],
            [Paper("a PNG picture renamed to .pdf", bank, _png())],
            [Paper("an empty file", bank, b"")],
            [Paper("one byte over the size limit (25 MB)", bank, files[bank].ljust(IngestLimits().max_file_bytes + 1, b"\0"))],
        ],
    )  # fmt: skip
    bundle = demo_bundle(build_scenario_a(1)[0], BUSINESS)
    itr = _itr_pdf(bundle.itr_returns[0])
    yield (
        "Other papers",
        "The first six went into one case, as an officer would send them.",
        [
            [Paper(name, slot, files[slot]) for slot, name in NAMES.items()],
            [Paper("GST return (GSTR-3B), public form", "GST_RETURN_3B", render_gst_return_public(bundle.gst_returns[0]).pdf)],
            [Paper("income tax return (ITR)", "ITR", itr)],
        ],
    )  # fmt: skip
    yield (
        "Other papers that should be refused",
        "",
        [
            [Paper("KYC record as a photo", "KYC", _pictures(files["KYC"]))],
            [Paper("GST return in the bank statement's place", bank, files["GST_RETURN_3B"])],
            [Paper("KYC record with a password", "KYC", _encrypted(files["KYC"]))],
            [Paper("ITR cut off in the middle", "ITR", itr[: len(itr) // 2])],
        ],
    )


def said() -> dict[str, str]:
    """`{code: sentence}` as the web page prints them."""
    text = (ROOT / "web/src/errors.ts").read_text(encoding="utf-8")
    return dict(re.findall(r'"(E-[A-Z]+-\d+)":\s*"([^"]*)"', text))


def outcomes(papers: list[Paper], sentences: dict[str, str]) -> list[str]:
    """One row of the table for each file of this case."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        desk = Desk(Path(folder))
        case_id = desk.h.create_case(BUSINESS)
        at_upload: dict[str, str] = {}
        for paper in papers:
            holder = (BUSINESS, "APPLICANT") if paper.slot == "BANK_STATEMENT" else (None, None)
            try:
                desk.send(case_id, lab.File(paper.slot, "file.pdf", paper.pdf, *holder))
            except UploadError as exc:
                at_upload[paper.slot] = exc.code
        if len(at_upload) < len(papers):
            with contextlib.suppress(AssertionError):  # no review: the case waits for more papers
                desk.run(case_id)
        by_slot = {d["doc_type"]: d for d in desk.get(case_id, "/workflow")["documents"]}
        rows = []
        for paper in papers:
            if code := at_upload.get(paper.slot):
                rows.append(_row(paper, "refused at the upload", code, [sentences[code]], None))
                continue
            doc = by_slot[paper.slot]
            (code,) = desk.h.conn.execute(
                "SELECT error_code FROM document_profiles WHERE doc_id = ?", (doc["doc_id"],)
            ).fetchone()
            found = [
                json.loads(row[0])
                for row in desk.h.conn.execute(
                    "SELECT payload_json FROM findings WHERE case_id = ? AND agent = ? ORDER BY code",
                    (case_id, AgentName.INTAKE),
                )
            ]
            mine = [f for f in found if f["params"].get("doc_id") == doc["doc_id"]]
            (lines,) = desk.h.conn.execute(
                "SELECT COUNT(*) FROM evidence WHERE doc_id = ? AND kind = 'T'", (doc["doc_id"],)
            ).fetchone()
            read = {"PARSED": "read", "PARTIAL": "read in part"}.get(doc["read_status"], "refused")
            if read == "read" and mine:
                read = "read, with a warning"
            codes = code or ", ".join(f"`{f['code']}`" for f in mine)
            rows.append(_row(paper, read, codes, [f["summary"] for f in mine], lines))
        return rows


def _row(paper: Paper, read: str, code: str, sentences: list[str], lines: int | None) -> str:
    count = ""
    if paper.slot == "BANK_STATEMENT":
        count = str(lines or 0) + (f" of {paper.drawn}" if paper.drawn is not None else "")
    words = " ".join(dict.fromkeys(sentences))
    return f"| {paper.label} | {read} | {code} | {words} | {count} |"


HEAD = """# Which files the app reads, and which it refuses

**All files are made up.** They were drawn by our own generators. The table says how the app treats each kind of
file. It does not say how it does on a real bank's or a real customer's file.

Every file went through the real upload service, the real worker and the real API, on commit
`{commit}`. The helper is `Desk` from the API tests: it hands the file to the upload service directly, and uses the API to open the case,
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
"""

FOOT = """
## Left out

- **GSTR-1.** No generator in this repo draws one: both GST generators make GSTR-3B only. The app has no reader for
  GSTR-1 either (`docs/architecture/DECISIONS_LOG.md`, item 63), so this table must not be read as if it did.
- **The right password.** The table shows only that a file with a password is stopped at the upload, not that it is
  read after the password is typed.
- **The upload over HTTP.** An empty file never gets that far: the web page stops it first with the same sentence, and
  the upload request itself refuses a size of 0.
- Files of two kinds with the same trouble, such as a financial statement as a photo, were not each tried.
"""


def main(path: str, commit: str) -> None:
    sentences, out = said(), [HEAD.format(commit=commit)]
    for heading, note, cases in groups():
        out.append(f"## {heading}\n")
        if note:
            out.append(f"{note}\n")
        out.append(
            "| File | Read or refused | Code | What the app says | Rows read |\n|---|---|---|---|---|"
        )
        for papers in cases:
            rows = outcomes(papers, sentences)
            out += rows
            sys.stderr.write("\n".join(rows) + "\n")
        out.append("")
    Path(path).write_text("\n".join(out).rstrip("\n") + "\n" + FOOT, encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
