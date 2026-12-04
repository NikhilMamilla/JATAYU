"""Spike S2: how reliable is OCR on amounts, and is `ocr_min_confidence` = 70 a safe threshold?

Throw-away code (spikes/hansika/README.md). Never imported by src/. Fixtures are generated here: S1's ruled statement
(synthetic scenario A rows, exact integer paise ground truth) is rasterised with pypdfium2 and degraded with Pillow and
numpy to imitate scans. Nothing is committed; no real document is used. Exceptions are reported by type only.

For every date and amount cell the OCR result is matched back to the generator's exact value by position, then
classified correct / wrong / missing with its Tesseract confidence. The question that matters is R8: how many WRONG
values carry a confidence >= 70, and how many of those the running-balance check (stage 7) catches.

Run from the repository root:
    docker compose -f docker/docker-compose.yml run --rm dev python spikes/hansika/s2_ocr/run.py
"""

from __future__ import annotations

import importlib.util
import io
import logging
import math
import shutil
import sys
import tempfile
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))

import numpy as np  # noqa: E402
import pypdfium2 as pdfium  # noqa: E402
import pytesseract  # noqa: E402
from PIL import Image, ImageFilter  # noqa: E402

PAGE_H = 842
PAGES = 2
THRESHOLDS = (0, 50, 60, 70, 80, 85, 90, 95)
COLS_EVAL = {0: "date", 2: "debit", 3: "credit", 4: "balance"}  # column index -> role


def load_s1():
    spec = importlib.util.spec_from_file_location(
        "s1", REPO / "spikes/hansika/s1_extraction/run.py"
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


S1 = load_s1()
COLS = S1.COLS


@dataclass(frozen=True)
class Condition:
    name: str
    dpi: int
    blur: float = 0.0
    noise: float = 0.0
    jpeg: int = 0
    rotate: float = 0.0
    low_contrast: bool = False


CONDITIONS = [
    Condition("clean 300 dpi", 300),
    Condition("clean 200 dpi", 200),
    Condition("clean 150 dpi", 150),
    Condition("clean 100 dpi", 100),
    Condition("300 dpi, blur 1.2 px", 300, blur=1.2),
    Condition("300 dpi, noise sigma 25", 300, noise=25),
    Condition("300 dpi, JPEG quality 25", 300, jpeg=25),
    Condition("300 dpi, skew 1.5 deg", 300, rotate=1.5),
    Condition("300 dpi, low contrast (ink 140, paper 230)", 300, low_contrast=True),
    Condition("poor scan: 150 dpi, blur 1, noise 15, JPEG 40", 150, blur=1.0, noise=15, jpeg=40),
]


# ------------------------------------------------------------------------------------------------ fixtures


def raster(pdf_path: Path, page_no: int, cond: Condition, seed: int) -> Image.Image:
    doc = pdfium.PdfDocument(str(pdf_path))
    img = doc[page_no].render(scale=cond.dpi / 72, grayscale=True).to_pil().convert("L")
    doc.close()
    if cond.low_contrast:
        a = np.asarray(img, dtype=np.float32)
        img = Image.fromarray((140 + a * (230 - 140) / 255).astype(np.uint8))
    if cond.blur:
        img = img.filter(ImageFilter.GaussianBlur(cond.blur))
    if cond.noise:
        rng = np.random.default_rng(seed)
        a = np.asarray(img, dtype=np.float32) + rng.normal(0, cond.noise, (img.height, img.width))
        img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    if cond.rotate:
        img = img.rotate(cond.rotate, resample=Image.BICUBIC, fillcolor=255)
    if cond.jpeg:
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=cond.jpeg)
        img = Image.open(io.BytesIO(buf.getvalue())).convert("L")
    return img


def _long_runs(dark: np.ndarray, length: int, axis: int) -> np.ndarray:
    """True where a pixel belongs to a run of at least `length` dark pixels along `axis`."""
    d = np.moveaxis(dark, axis, -1).astype(np.int32)
    c = np.concatenate([np.zeros(d.shape[:-1] + (1,), np.int32), np.cumsum(d, axis=-1)], axis=-1)
    full = (c[..., length:] - c[..., :-length]) == length  # window starting at i is all dark
    starts = np.concatenate([full, np.zeros(d.shape[:-1] + (length - 1,), bool)], axis=-1).astype(
        np.int32
    )
    s = np.concatenate(
        [np.zeros(d.shape[:-1] + (1,), np.int32), np.cumsum(starts, axis=-1)], axis=-1
    )
    idx = np.arange(d.shape[-1])
    covered = (s[..., idx + 1] - s[..., np.maximum(idx - length + 1, 0)]) > 0
    return np.moveaxis(covered, -1, axis)


def remove_lines(img: Image.Image, length: int = 100) -> Image.Image:
    """Paint horizontal and vertical runs of >= `length` dark pixels white (table rules, not text strokes)."""
    a = np.asarray(img, dtype=np.uint8).copy()
    dark = a < 128
    mask = _long_runs(dark, length, axis=1) | _long_runs(dark, length, axis=0)
    a[mask] = 255
    return Image.fromarray(a)


LAYOUTS = [
    ("unruled", False, False),
    ("ruled, as rendered", True, False),
    ("ruled, lines removed", True, True),
]
USABLE = ("unruled", "ruled, lines removed")


# ------------------------------------------------------------------------------------------------ OCR and matching


@dataclass
class Word:
    text: str
    conf: int  # floor of Tesseract's confidence: integer percent, as the contract wants
    cx: float
    cy: float


def ocr_words(img: Image.Image, config: str, offset: tuple[int, int] = (0, 0)) -> list[Word]:
    d = pytesseract.image_to_data(
        img, lang="eng", config=config, output_type=pytesseract.Output.DICT
    )
    out = []
    for i, text in enumerate(d["text"]):
        text = text.strip()
        conf = float(d["conf"][i])
        if not text or conf < 0:
            continue
        cx = offset[0] + d["left"][i] + d["width"][i] / 2
        cy = offset[1] + d["top"][i] + d["height"][i] / 2
        out.append(Word(text, math.floor(conf), cx, cy))
    return out


def unrotate(x: float, y: float, img: Image.Image, angle: float) -> tuple[float, float]:
    """Map a point in the rotated image back to the unrotated frame (PIL rotates counter-clockwise)."""
    if not angle:
        return x, y
    cx, cy = img.width / 2, img.height / 2
    t = math.radians(angle)
    dx, dy = x - cx, y - cy
    return cx + dx * math.cos(t) - dy * math.sin(t), cy + dx * math.sin(t) + dy * math.cos(t)


def cells_from_words(
    words: list[Word], img: Image.Image, cond: Condition, n_rows: int
) -> dict[tuple[int, int], list[Word]]:
    s = cond.dpi / 72
    cells: dict[tuple[int, int], list[Word]] = {}
    for w in words:
        x, y = unrotate(w.cx, w.cy, img, cond.rotate)
        x_pt, y_pt = x / s, PAGE_H - y / s
        row = round(
            (780 - 16 - (y_pt - 3)) / 16
        )  # row i has baseline 780 - 16 * (i + 1); text centre ~ +3 pt
        if not 0 <= row < n_rows or abs((780 - 16 * (row + 1) + 3) - y_pt) > 7:
            continue
        col = next((k for k in range(len(COLS) - 1) if COLS[k] <= x_pt < COLS[k + 1]), None)
        if col is None:
            continue
        cells.setdefault((row, col), []).append(w)
    for v in cells.values():
        v.sort(key=lambda w: w.cx)
    return cells


@dataclass
class Token:
    cond: str
    page: int
    row: int
    role: str
    truth: str
    got: str | None
    conf: int | None

    @property
    def status(self) -> str:
        if self.got is None:
            return "missing"
        return "correct" if self.got == self.truth else "wrong"


def evaluate_page(cells, truth_rows, cond: Condition, page: int) -> tuple[list[Token], list[str]]:
    tokens = []
    phantoms = []
    for r, (d, _, dr, cr, bal) in enumerate(truth_rows):
        truth = {
            0: d,
            2: S1.inr(dr) if dr is not None else None,
            3: S1.inr(cr) if cr is not None else None,
            4: S1.inr(bal),
        }
        for col, role in COLS_EVAL.items():
            ws = cells.get((r, col), [])
            got = "".join(w.text for w in ws) if ws else None
            conf = min(w.conf for w in ws) if ws else None
            if truth[col] is None:
                if got:
                    phantoms.append(got)
                continue
            tokens.append(Token(cond.name, page, r, role, truth[col], got, conf))
    return tokens, phantoms


def balance_check(tokens: list[Token], truth_rows, prev_balance: int) -> dict[int, str]:
    """Stage 7 row check on OCR values: prev + credit - debit == balance, exact to the paisa."""
    by_row: dict[int, dict[str, Token]] = {}
    for t in tokens:
        by_row.setdefault(t.row, {})[t.role] = t
    out = {}
    prev = prev_balance
    prev_truth = prev_balance
    for r in range(len(truth_rows)):
        _, _, t_dr, t_cr, t_bal = truth_rows[r]
        if prev_truth + (t_cr or 0) - (t_dr or 0) != t_bal:
            # The fixture concatenates one statement per seed. At a statement boundary the check starts from that
            # statement's own opening balance (as if its printed opening line were read correctly), so the
            # fixture's own seams are never counted as catches.
            prev = t_bal - (t_cr or 0) + (t_dr or 0)
            STATS["statement boundaries"] += 1
        prev_truth = t_bal
        cells = by_row.get(r, {})
        vals = {}
        ok = True
        for role in ("debit", "credit", "balance"):
            if role in cells:
                v = S1.to_paise(cells[role].got or "")
                if v is None:
                    ok = False
                vals[role] = v
        if not ok or vals.get("balance") is None:
            out[r] = "unverifiable"
            prev = None
            continue
        if prev is None:
            out[r] = "unverifiable"
        else:
            out[r] = (
                "pass"
                if prev + (vals.get("credit") or 0) - (vals.get("debit") or 0) == vals["balance"]
                else "BREAK"
            )
        prev = vals["balance"]
    return out


STATS: Counter = Counter()

PERIOD = ("2025-04-01", "2026-03-31")  # scenario A statement period


def parse_date(s: str | None):
    import re
    from datetime import date

    m = re.fullmatch(r"(\d{2})-(\d{2})-(\d{4})", s or "")
    if not m:
        return None
    try:
        return date(int(m[3]), int(m[2]), int(m[1]))
    except ValueError:
        return None


def date_check(page_tokens: list[Token]) -> dict[int, str]:
    """Row date sanity on OCR values: parseable, inside the statement period, not earlier than the previous row."""
    from datetime import date

    lo, hi = (date.fromisoformat(x) for x in PERIOD)
    dates = {t.row: parse_date(t.got) for t in page_tokens if t.role == "date"}
    out = {}
    for r in sorted(dates):
        d = dates[r]
        if d is None:
            out[r] = "unparseable"
        elif not lo <= d <= hi:
            out[r] = "outside period"
        elif (dates.get(r - 1) and d < dates[r - 1]) or (dates.get(r + 1) and d > dates[r + 1]):
            out[r] = "out of order"
        else:
            out[r] = "pass"
    return out


# ------------------------------------------------------------------------------------------------ main


def main() -> None:
    import importlib.metadata as md

    print("# Spike S2 results")
    print(
        f"\nTesseract {pytesseract.get_tesseract_version()}, pytesseract {md.version('pytesseract')}, "
        f"pypdfium2 {md.version('pypdfium2')}, Pillow {md.version('Pillow')}, numpy {np.__version__}"
    )
    tmp = Path(tempfile.mkdtemp(prefix="s2_"))
    try:
        truth = S1.ground_truth_rows(range(1, 11))
        rows_per_page = S1.ROWS_PER_PAGE
        pdfs = {}
        for ruled in (True, False):
            pdfs[ruled] = tmp / f"ruled_{ruled}.pdf"
            S1.render_statement(pdfs[ruled], truth[: PAGES * rows_per_page], ruled=ruled)
        pdf = pdfs[False]
        opening = truth[0][4] - (truth[0][3] or 0) + (truth[0][2] or 0)

        variants = [("psm 6 (one block), full page", "--psm 6")]
        all_tokens: list[Token] = []
        per_cond = []
        page_flags = Counter()
        caught = Counter()
        timing = {}
        phantom_total = Counter()
        for (layout, ruled, clean), (ci, cond0) in [
            (lay, cc) for lay in LAYOUTS for cc in enumerate(CONDITIONS)
        ]:
            cond = Condition(
                f"{layout} / {cond0.name}",
                cond0.dpi,
                cond0.blur,
                cond0.noise,
                cond0.jpeg,
                cond0.rotate,
                cond0.low_contrast,
            )
            t_ms = 0
            cond_tokens = []
            prev = opening
            for p in range(PAGES):
                rows = truth[p * rows_per_page : (p + 1) * rows_per_page]
                img = raster(pdfs[ruled], p, cond, seed=ci * 10 + p)
                t0 = time.perf_counter()
                if clean:
                    img = remove_lines(img, length=max(30, round(100 * cond.dpi / 300)))
                words = ocr_words(img, variants[0][1])
                t_ms += (time.perf_counter() - t0) * 1000
                cells = cells_from_words(words, img, cond, len(rows))
                toks, phantoms = evaluate_page(cells, rows, cond, p)
                phantom_total[cond.name] += len(phantoms)
                checks = balance_check(toks, rows, prev)
                prev = rows[-1][4]
                if cond.name.split(" / ")[0] in USABLE:
                    by_row = {}
                    for t in toks:
                        by_row.setdefault(t.row, []).append(t.status)
                    for r, st in checks.items():
                        clean_here = all(x == "correct" for x in by_row.get(r, []))
                        clean_prev = r == 0 or all(x == "correct" for x in by_row.get(r - 1, []))
                        if st == "BREAK" and clean_here and clean_prev:
                            STATS["BREAK on a row whose OCR values are all correct"] += 1
                for t in toks:
                    if (
                        t.status == "wrong"
                        and t.conf is not None
                        and t.conf >= 70
                        and t.role != "date"
                    ):
                        caught[(cond.name, "wrong>=70 amount")] += 1
                        nearby = {checks.get(t.row), checks.get(t.row + 1)}
                        if "BREAK" in nearby or "unverifiable" in nearby:
                            caught[(cond.name, "caught by balance check")] += 1
                dchk = date_check(toks)
                for t in toks:
                    if (
                        t.role == "date"
                        and t.status == "wrong"
                        and t.conf is not None
                        and t.conf >= 70
                    ):
                        caught[(cond.name, "wrong>=70 date")] += 1
                        caught[(cond.name, f"date {dchk.get(t.row)}")] += 1
                for th in THRESHOLDS:
                    if any(t.conf is None or t.conf < th for t in toks):
                        page_flags[(cond.name, th)] += 1
                cond_tokens += toks
            timing[cond.name] = round(t_ms / PAGES)
            all_tokens += cond_tokens
            per_cond.append((cond, cond_tokens))

        # ---- 1. accuracy per condition
        print(
            f"\n## 1. Token accuracy per condition ({PAGES} pages x {rows_per_page} rows each; dates, debits/credits, balances)\n"
        )
        print(
            "| Layout and condition | tokens | correct | wrong | missing | wrong with conf >= 70 | min conf of a correct token | max conf of a wrong token | phantom text in empty cells | OCR ms per page |"
        )
        print("|---|---|---|---|---|---|---|---|---|---|")
        for cond, toks in per_cond:
            st = Counter(t.status for t in toks)
            wrong70 = sum(
                1 for t in toks if t.status == "wrong" and t.conf is not None and t.conf >= 70
            )
            cc = [t.conf for t in toks if t.status == "correct" and t.conf is not None]
            wc = [t.conf for t in toks if t.status == "wrong" and t.conf is not None]
            print(
                f"| {cond.name} | {len(toks)} | {st['correct']} | {st['wrong']} | {st['missing']} | {wrong70} "
                f"| {min(cc) if cc else '-'} | {max(wc) if wc else '-'} | {phantom_total[cond.name]} | {timing[cond.name]:,} |"
            )

        # ---- 2. wrong tokens in detail
        usable = [t for t in all_tokens if t.cond.split(" / ")[0] in USABLE]
        all_tokens = usable
        wrong = [t for t in usable if t.status == "wrong"]
        shown = [t for t in wrong if t.conf is not None and t.conf >= 60]
        print(
            f"\n## 2. Wrong tokens with conf >= 60 in the usable pipelines ({len(shown)} of {len(wrong)} wrong)\n"
        )
        print("Usable pipelines: " + ", ".join(USABLE) + ". Pooled sections 2-5 use only these.\n")
        if shown:
            print("| Layout and condition | role | truth (synthetic) | OCR read | conf |")
            print("|---|---|---|---|---|")
            for t in sorted(shown, key=lambda t: -(t.conf or -1)):
                print(f"| {t.cond} | {t.role} | `{t.truth}` | `{t.got}` | {t.conf} |")

        # ---- 3. threshold sweep
        amounts = [t for t in usable if t.role != "date"]
        print("\n## 3. Threshold sweep, all conditions pooled (amount tokens only)\n")
        print(
            "| Threshold | accepted | accepted but WRONG | correct but rejected (officer must confirm) | missing | pages flagged (of "
            + str(PAGES * len(CONDITIONS) * len(USABLE))
            + ") |"
        )
        print("|---|---|---|---|---|---|")
        for th in THRESHOLDS:
            acc = [t for t in amounts if t.conf is not None and t.conf >= th]
            acc_wrong = sum(1 for t in acc if t.status == "wrong")
            rej_correct = sum(
                1 for t in amounts if t.status == "correct" and t.conf is not None and t.conf < th
            )
            miss = sum(1 for t in amounts if t.status == "missing")
            flagged = sum(
                v
                for (name, t), v in page_flags.items()
                if t == th and name.split(" / ")[0] in USABLE
            )
            print(f"| {th} | {len(acc)} | {acc_wrong} | {rej_correct} | {miss} | {flagged} |")

        print(
            "\n### 3b. Pages that would be flagged LOW_OCR_CONFIDENCE (any date/amount token below the threshold)\n"
        )
        print(f"| Layout and condition | flagged at 70 (of {PAGES}) | flagged at 80 (of {PAGES}) |")
        print("|---|---|---|")
        for cond, _ in per_cond:
            if cond.name.split(" / ")[0] in USABLE:
                print(
                    f"| {cond.name} | {page_flags[(cond.name, 70)]} | {page_flags[(cond.name, 80)]} |"
                )

        # ---- 4. balance check
        print(
            "\n## 4. Does the running-balance check catch the dangerous errors (wrong amount, conf >= 70)?\n"
        )
        print(
            "| Condition | wrong amounts with conf >= 70 | rows flagged by the balance check (break or unverifiable) |"
        )
        print("|---|---|---|")
        tot_w = tot_c = 0
        for cond, _ in per_cond:
            if cond.name.split(" / ")[0] not in USABLE:
                continue
            w = caught[(cond.name, "wrong>=70 amount")]
            c = caught[(cond.name, "caught by balance check")]
            tot_w += w
            tot_c += c
            if w:
                print(f"| {cond.name} | {w} | {c} |")
        print(f"\nTotal: {tot_c}/{tot_w} dangerous amount errors caught by the balance check.")
        print(
            f"Self-check: fixture statement boundaries handled as new openings: {STATS['statement boundaries']}; "
            f"BREAK on a row whose OCR values, and the previous row's, are all correct (usable pipelines): "
            f"{STATS['BREAK on a row whose OCR values are all correct']} (must be 0)."
        )
        dates70 = [
            t
            for t in all_tokens
            if t.role == "date" and t.status == "wrong" and t.conf is not None and t.conf >= 70
        ]
        print(
            f"Wrong DATES with conf >= 70 (the balance check does not cover dates): {len(dates70)}."
        )
        dc = Counter()
        for cond, _ in per_cond:
            if cond.name.split(" / ")[0] in USABLE:
                for k in ("pass", "unparseable", "outside period", "out of order", "None"):
                    dc[k] += caught[(cond.name, f"date {k}")]
        print(
            f"Date sanity check (parseable dd-mm-yyyy, inside {PERIOD[0]}..{PERIOD[1]}, not out of row order) on those "
            f"{len(dates70)}: unparseable {dc['unparseable']}, outside period {dc['outside period']}, "
            f"out of order {dc['out of order']}, **passed (undetected) {dc['pass']}**."
        )
        undetected = []
        for cond, toks in per_cond:
            if cond.name.split(" / ")[0] not in USABLE:
                continue
            for p in range(PAGES):
                pt = [t for t in toks if t.page == p]
                chk = date_check(pt)
                undetected += [
                    t
                    for t in pt
                    if t.role == "date"
                    and t.status == "wrong"
                    and t.conf is not None
                    and t.conf >= 70
                    and chk.get(t.row) == "pass"
                ]
        if undetected:
            print("\n| Undetected wrong date | truth | OCR read | conf |")
            print("|---|---|---|---|")
            for t in undetected:
                print(f"| {t.cond} | `{t.truth}` | `{t.got}` | {t.conf} |")

        # ---- 5. confidence distribution
        print("\n## 5. Confidence distribution of amount tokens, all conditions pooled\n")
        bands = [(0, 50), (50, 60), (60, 70), (70, 80), (80, 90), (90, 101)]
        print("| Confidence | correct | wrong |")
        print("|---|---|---|")
        for lo, hi in bands:
            c = sum(
                1
                for t in amounts
                if t.status == "correct" and t.conf is not None and lo <= t.conf < hi
            )
            w = sum(
                1
                for t in amounts
                if t.status == "wrong" and t.conf is not None and lo <= t.conf < hi
            )
            print(f"| {lo}-{hi - 1 if hi <= 100 else 100} | {c} | {w} |")

        # ---- 6. logging
        print("\n## 6. Does pytesseract log document text?\n")

        class Capture(logging.Handler):
            def __init__(self) -> None:
                super().__init__(logging.DEBUG)
                self.records: list[logging.LogRecord] = []

            def emit(self, record: logging.LogRecord) -> None:
                self.records.append(record)

        cap = Capture()
        root = logging.getLogger()
        root.addHandler(cap)
        root.setLevel(logging.DEBUG)
        img = raster(pdf, 0, CONDITIONS[0], seed=0)
        ocr_words(img, "--psm 6")
        try:
            pytesseract.image_to_data(Image.new("L", (1, 1), 255), config="--psm 99")
        except Exception as e:
            print(
                f"Bad config raised {type(e).__name__} (message not printed: it may carry tool output)."
            )
        root.removeHandler(cap)
        root.setLevel(logging.WARNING)
        names = sorted({r.name for r in cap.records})
        leak = any("SYNTHETIC" in r.getMessage() or "NEFT" in r.getMessage() for r in cap.records)
        print(
            f"Log records during OCR: {len(cap.records)} (loggers: {names or '-'}); document text in a record: {'YES' if leak else 'no'}."
        )
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
