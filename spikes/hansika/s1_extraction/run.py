"""Spike S1: is pdfplumber enough for text, per-character attributes and tables?

Also measures what the two PROVISIONAL caps (`max_pdf_objects`, `max_decompressed_stream_bytes`) should be.

Throw-away code (spikes/hansika/README.md). Never imported by src/. All fixtures are generated here, in a
temporary directory, from the synthetic generator (scenario A, fake data) and from obviously fake text; nothing
is committed and no real document is used. Exceptions are reported by type name only, never by message,
because library messages can carry document bytes.

Run from the repository root:
    docker compose -f docker/docker-compose.yml run --rm dev python spikes/hansika/s1_extraction/run.py
"""

from __future__ import annotations

import io
import json
import logging
import os
import re
import resource
import shutil
import subprocess
import sys
import tempfile
import time
import zlib
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))

PAGE_W, PAGE_H = 595, 842  # A4 in points
ROWS_PER_PAGE = 40
COLS = [36, 96, 316, 406, 486, 566]  # Date | Narration | Debit | Credit | Balance
TIMEOUT_S = 120  # IngestLimits.parse_timeout_s
MEM_BYTES = 2 * 1024**3  # IngestLimits.parse_memory_bytes
DATE_RE = re.compile(r"^\d{2}-\d{2}-\d{4}$")
AMT_RE = re.compile(r"^-?[0-9][0-9,]*\.[0-9]{2}$")


# --------------------------------------------------------------------------------------------- helpers


def inr(paise: int) -> str:
    """Indian digit grouping, integer arithmetic only: 123456789 -> '12,34,567.89'."""
    neg = paise < 0
    rupees, p = divmod(abs(paise), 100)
    s = str(rupees)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join([*groups, tail])
    return f"{'-' if neg else ''}{s}.{p:02d}"


def to_paise(s: str) -> int | None:
    s = s.strip()
    if not AMT_RE.match(s):
        return None
    return int(s.replace(",", "").replace(".", ""))


def ms(t0: float) -> int:
    return round((time.perf_counter() - t0) * 1000)


def mib(n: int) -> str:
    return f"{n / 1024 / 1024:.1f} MiB"


# --------------------------------------------------------------------------------------------- fixtures

Row = tuple[str, str, int | None, int | None, int]  # date, narration, debit, credit, balance


def ground_truth_rows(seeds: range) -> list[Row]:
    from synthetic.scenarios.clean import build_scenario_a

    rows: list[Row] = []
    for seed in seeds:
        bundle, _ = build_scenario_a(seed)
        for t in bundle.bank_statements[0].transactions:
            dr = t.amount_paise if t.direction == "DR" else None
            cr = t.amount_paise if t.direction == "CR" else None
            assert t.balance_after_paise is not None
            rows.append(
                (t.txn_date.strftime("%d-%m-%Y"), t.narration, dr, cr, t.balance_after_paise)
            )
    return rows


def render_statement(path: Path, rows: list[Row], ruled: bool, pages: int | None = None) -> None:
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(path), pagesize=(PAGE_W, PAGE_H), invariant=1)
    n_pages = pages if pages is not None else -(-len(rows) // ROWS_PER_PAGE)
    for p in range(n_pages):
        c.setFont("Helvetica-Bold", 11)
        c.drawString(36, 812, "SYNTHETIC BANK - STATEMENT OF ACCOUNT (FAKE DATA, SPIKE S1)")
        c.setFont("Helvetica", 8)
        c.drawString(36, 798, f"Account SYN-ACCT-0001   Page {p + 1} of {n_pages}")
        y = 780
        c.setFont("Helvetica-Bold", 8)
        for label, (x0, x1), right in zip(
            ["Date", "Narration", "Debit", "Credit", "Balance"],
            zip(COLS, COLS[1:]),
            [False, False, True, True, True],
        ):
            if right:
                c.drawRightString(x1 - 3, y, label)
            else:
                c.drawString(x0 + 3, y, label)
        c.setFont("Helvetica", 8)
        lines_y = [y + 11, y - 4]
        for i in range(ROWS_PER_PAGE):
            idx = p * ROWS_PER_PAGE + i
            if pages is None and idx >= len(rows):
                break
            d, narr, dr, cr, bal = rows[idx % len(rows)]
            y -= 16
            while stringWidth(narr, "Helvetica", 8) > COLS[2] - COLS[1] - 6:
                narr = narr[:-1]
            c.drawString(COLS[0] + 3, y, d)
            c.drawString(COLS[1] + 3, y, narr)
            if dr is not None:
                c.drawRightString(COLS[3] - 3, y, inr(dr))
            if cr is not None:
                c.drawRightString(COLS[4] - 3, y, inr(cr))
            c.drawRightString(COLS[5] - 3, y, inr(bal))
            lines_y.append(y - 4)
        if ruled:
            c.setLineWidth(0.5)
            for ly in lines_y:
                c.line(COLS[0], ly, COLS[-1], ly)
            for x in COLS:
                c.line(x, lines_y[0], x, lines_y[-1])
        c.showPage()
    c.save()


TRICKS = [
    ("T01NORMAL", "plain black 10pt text (control)"),
    ("T02WHITE", "white fill colour on white page"),
    ("T03NEARWHITE", "fill colour 0.97 grey"),
    ("T04RENDER3", "text render mode 3 (invisible)"),
    ("T05TINY", "font size 0.5pt"),
    ("T06OFFPAGE", "drawn at x = -400 (outside MediaBox)"),
    ("T07COVERED", "black text under a white rectangle drawn after it"),
    ("T08CLIPPED", "outside the active clip path"),
    ("T09HSCALE", "horizontal scaling 1 %"),
    ("T10SAMEBG", "yellow text on a yellow rectangle"),
]


def render_tricks(path: Path) -> None:
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(path), pagesize=(PAGE_W, PAGE_H), invariant=1)
    y = 780
    for token, _ in TRICKS:
        c.saveState()
        c.setFont("Helvetica", 10)
        c.setFillColorRGB(0, 0, 0)
        if token == "T02WHITE":
            c.setFillColorRGB(1, 1, 1)
        elif token == "T03NEARWHITE":
            c.setFillColorRGB(0.97, 0.97, 0.97)
        elif token == "T05TINY":
            c.setFont("Helvetica", 0.5)
        elif token == "T10SAMEBG":
            c.setFillColorRGB(1, 1, 0)
            c.rect(70, y - 3, 140, 13, fill=1, stroke=0)
        if token == "T04RENDER3":
            t = c.beginText(72, y)
            t.setTextRenderMode(3)
            t.textOut(f"{token} hidden 99,999.00")
            c.drawText(t)
        elif token == "T09HSCALE":
            t = c.beginText(72, y)
            t.setHorizScale(1)
            t.textOut(f"{token} hidden 99,999.00")
            c.drawText(t)
        elif token == "T06OFFPAGE":
            c.drawString(-400, y, f"{token} hidden 99,999.00")
        elif token == "T08CLIPPED":
            p = c.beginPath()
            p.rect(0, 0, 10, 10)
            c.clipPath(p, stroke=0, fill=0)
            c.drawString(72, y, f"{token} hidden 99,999.00")
        else:
            c.drawString(72, y, f"{token} hidden 99,999.00")
        if token == "T07COVERED":
            c.setFillColorRGB(1, 1, 1)
            c.rect(70, y - 3, 200, 13, fill=1, stroke=0)
        c.restoreState()
        y -= 30
    c.showPage()
    c.save()


def render_rotations(path: Path) -> None:
    """Page 1: upright text, page /Rotate 90 set afterwards. Page 2: text drawn rotated in the content."""
    from pypdf import PdfReader, PdfWriter
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(PAGE_W, PAGE_H), invariant=1)
    c.setFont("Helvetica", 12)
    c.drawString(72, 700, "ROTATE90 balance 12,345.67")
    c.showPage()
    c.setFont("Helvetica", 12)
    c.translate(300, 300)
    c.rotate(90)
    c.drawString(0, 0, "CONTENTROT balance 76,543.21")
    c.showPage()
    c.save()
    w = PdfWriter(clone_from=PdfReader(io.BytesIO(buf.getvalue())))
    w.pages[0].rotate(90)
    with path.open("wb") as f:
        w.write(f)


def render_no_tounicode(path: Path) -> None:
    """An embedded TrueType subset with its /ToUnicode map removed (T-EXT-04, broken encoding)."""
    import reportlab
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import NameObject
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    vera = Path(reportlab.__file__).parent / "fonts" / "Vera.ttf"
    pdfmetrics.registerFont(TTFont("SynVera", str(vera)))
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(PAGE_W, PAGE_H), invariant=1)
    c.setFont("SynVera", 12)
    c.drawString(72, 700, "NOMAP balance 45,678.90 on 05-04-2025")
    c.showPage()
    c.save()
    w = PdfWriter(clone_from=PdfReader(io.BytesIO(buf.getvalue())))
    removed = 0
    for font in w.pages[0]["/Resources"]["/Font"].values():
        fd = font.get_object()
        if "/ToUnicode" in fd:
            del fd[NameObject("/ToUnicode")]
            removed += 1
    assert removed, "fixture broken: no /ToUnicode found to remove"
    with path.open("wb") as f:
        w.write(f)


def render_scan_page(path: Path, dpi: int, mode: str) -> tuple[int, int]:
    """A text-less page holding one A4 raster at `dpi` (fake text drawn into the pixels)."""
    from PIL import Image, ImageDraw
    from reportlab import rl_config
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    rl_config.useA85 = 0
    w, h = round(8.27 * dpi), round(11.69 * dpi)
    img = Image.new(mode, (w, h), "white")
    d = ImageDraw.Draw(img)
    for i in range(40):
        d.text(
            (dpi // 2, dpi // 2 + i * dpi // 6), f"SCAN FAKE ROW {i:02d}  12,345.67", fill="black"
        )
    c = canvas.Canvas(str(path), pagesize=(PAGE_W, PAGE_H), invariant=1)
    c.drawImage(ImageReader(img), 0, 0, PAGE_W, PAGE_H)
    c.showPage()
    c.save()
    return w, h


def write_object_flood(path: Path, n: int) -> None:
    """A valid one-page PDF whose catalog references `n` extra null objects (classic xref table)."""
    out = io.BytesIO()
    out.write(b"%PDF-1.7\n")
    offsets: dict[int, int] = {}

    def obj(num: int, body: bytes) -> None:
        offsets[num] = out.tell()
        out.write(b"%d 0 obj\n" % num + body + b"\nendobj\n")

    junk = b"[" + b" ".join(b"%d 0 R" % i for i in range(5, n + 5)) + b"]"
    obj(1, b"<< /Type /Catalog /Pages 2 0 R /SynJunk " + junk + b" >>")
    obj(2, b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    obj(3, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R >>")
    content = b"BT /F1 12 Tf 72 700 Td ET"
    obj(4, b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream")
    for i in range(5, n + 5):
        obj(i, b"null")
    xref = out.tell()
    size = n + 5
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % size)
    for i in range(1, size):
        out.write(b"%010d 00000 n \n" % offsets[i])
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (size, xref))
    path.write_bytes(out.getvalue())


def write_flate_bomb(path: Path, decoded_bytes: int) -> int:
    """A one-page PDF whose content stream is `decoded_bytes` of spaces, Flate-compressed."""
    from pypdf import PdfWriter
    from pypdf.generic import EncodedStreamObject, NameObject, NumberObject

    w = PdfWriter()
    page = w.add_blank_page(PAGE_W, PAGE_H)
    s = EncodedStreamObject()
    comp = zlib.compressobj(9)
    chunk = b" " * (1024 * 1024)
    parts = [comp.compress(chunk) for _ in range(decoded_bytes // len(chunk))]
    parts.append(comp.flush())
    s._data = b"".join(parts)
    s[NameObject("/Filter")] = NameObject("/FlateDecode")
    s[NameObject("/Length")] = NumberObject(len(s._data))
    page[NameObject("/Contents")] = w._add_object(s)
    with path.open("wb") as f:
        w.write(f)
    return len(s._data)


# --------------------------------------------------------------------------------------------- child tasks


def vm_hwm_kib(pid: int | str = "self") -> int | None:
    """Peak RSS of one process image (VmHWM is per address space, so it resets at exec)."""
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmHWM:"):
                return int(line.split()[1])
    except OSError:
        return None
    return None


def child_main(task: str, path: str) -> None:
    import traceback

    logging.disable(logging.CRITICAL)
    n = 0
    try:
        if task == "plumber_words":
            import pdfplumber

            with pdfplumber.open(path) as pdf:
                for page in pdf.pages:
                    n += len(page.extract_words())
                    page.flush_cache()
        elif task == "plumber_words_tables":
            import pdfplumber

            with pdfplumber.open(path) as pdf:
                for page in pdf.pages:
                    n += len(page.extract_words())
                    page.extract_tables()
                    page.flush_cache()
        elif task == "plumber_text":
            import pdfplumber

            with pdfplumber.open(path) as pdf:
                for page in pdf.pages:
                    n += len(page.extract_text() or "")
                    page.flush_cache()
        elif task == "plumber_text_close":
            import pdfplumber

            with pdfplumber.open(path) as pdf:
                for page in pdf.pages:
                    n += len(page.extract_text() or "")
                    page.close()  # flush_cache() leaves the per-page text map alive (measured)
        elif task == "pypdf_text":
            from pypdf import PdfReader

            for page in PdfReader(path).pages:
                n += len(page.extract_text() or "")
        elif task == "pypdf_resolve_all":
            from pypdf import PdfReader

            r = PdfReader(path)
            for i in range(1, int(r.trailer["/Size"])):
                r.get_object(i)
                n += 1
        elif task == "pdfium_text":
            import pypdfium2 as pdfium

            doc = pdfium.PdfDocument(path)
            for i in range(len(doc)):
                tp = doc[i].get_textpage()
                n += len(tp.get_text_range())
        elif task == "pdfium_render":
            import pypdfium2 as pdfium

            doc = pdfium.PdfDocument(path)
            for i in range(len(doc)):
                bmp = doc[i].render(scale=300 / 72)
                n += bmp.width * bmp.height
        else:
            raise SystemExit(f"unknown task {task}")
        print(json.dumps({"ok": True, "n": n, "hwm": vm_hwm_kib()}))
    except BaseException as e:  # type and raising line only: messages can carry document bytes
        tb = traceback.extract_tb(e.__traceback__)[-1]
        where = f"{Path(tb.filename).parent.name}/{Path(tb.filename).name}:{tb.lineno}"
        print(
            json.dumps({"ok": False, "err": f"{type(e).__name__} at {where}", "hwm": vm_hwm_kib()})
        )


def run_child(task: str, path: Path, mem: int = MEM_BYTES, timeout: int = TIMEOUT_S) -> dict:
    def limits() -> None:
        resource.setrlimit(resource.RLIMIT_AS, (mem, mem))

    t0 = time.perf_counter()
    proc = subprocess.Popen(
        [sys.executable, __file__, "--child", task, str(path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        preexec_fn=limits,
    )
    status, polled = 0, 0
    time.sleep(0.05)  # let exec replace the forked image before sampling VmHWM
    while True:
        polled = max(polled, vm_hwm_kib(proc.pid) or 0)
        pid, status, _ = os.wait4(proc.pid, os.WNOHANG)
        if pid:
            break
        if time.perf_counter() - t0 > timeout:
            proc.kill()
            os.wait4(proc.pid, 0)
            return {
                "task": task,
                "ok": False,
                "err": "TIMEOUT (killed)",
                "ms": ms(t0),
                "rss": polled,
                "n": "-",
            }
        time.sleep(0.02)
    out = proc.stdout.read().decode() if proc.stdout else ""
    res: dict = {"task": task, "ms": ms(t0), "rss": polled, "n": "-"}
    try:
        res.update(json.loads(out.strip().splitlines()[-1]))
        res["rss"] = max(polled, res.pop("hwm") or 0)
    except (IndexError, json.JSONDecodeError):
        sig = -os.WTERMSIG(status) if os.WIFSIGNALED(status) else os.WEXITSTATUS(status)
        res.update({"ok": False, "err": f"CRASH (exit {sig})"})
    return res


def fmt_child(r: dict) -> str:
    outcome = "ok" if r["ok"] else r["err"]
    return (
        f"| {r['task']} | {outcome} | {r['n']:,} | {r['ms']:,} | {r['rss'] // 1024:,} |"
        if r["n"] != "-"
        else f"| {r['task']} | {outcome} | - | {r['ms']:,} | {r['rss'] // 1024:,} |"
    )


# --------------------------------------------------------------------------------------------- measurements


def parse_table_rows(
    table: list[list[str | None]], header_idx: dict[str, int] | None
) -> list[tuple]:
    out = []
    for raw in table:
        cells = [(c or "").strip() for c in raw]
        if not cells or not DATE_RE.match(cells[0]):
            continue
        if header_idx is None:
            out.append(("AMBIGUOUS",))
            continue
        get = lambda k: to_paise(cells[header_idx[k]]) if header_idx[k] < len(cells) else None  # noqa: E731
        out.append((cells[0], get("Debit"), get("Credit"), get("Balance")))
    return out


def header_index(table: list[list[str | None]]) -> dict[str, int] | None:
    for raw in table:
        cells = [(c or "").strip() for c in raw]
        if {"Debit", "Credit", "Balance"} <= set(cells):
            return {k: cells.index(k) for k in ("Debit", "Credit", "Balance")}
    return None


def words_layout_rows(page) -> list[tuple]:
    """The layout-profile baseline: words -> lines by `top`, columns by the header words' right edges."""
    words = page.extract_words()
    head = {w["text"]: w for w in words if w["text"] in ("Debit", "Credit", "Balance")}
    if len(head) < 3:
        return []
    lines: dict[int, list[dict]] = {}
    for w in words:
        lines.setdefault(round(w["top"] / 3), []).append(w)
    out = []
    for key in sorted(lines):
        ws = sorted(lines[key], key=lambda w: w["x0"])
        if not DATE_RE.match(ws[0]["text"]):
            continue
        vals: dict[str, int | None] = {"Debit": None, "Credit": None, "Balance": None}
        for w in ws[1:]:
            p = to_paise(w["text"])
            if p is None:
                continue
            col = min(head, key=lambda k: abs(head[k]["x1"] - w["x1"]))
            vals[col] = p
        out.append((ws[0]["text"], vals["Debit"], vals["Credit"], vals["Balance"]))
    return out


def score(extracted: list[tuple], truth: list[tuple]) -> tuple[int, int]:
    exact = sum(1 for a, b in zip(extracted, truth) if a == b)
    return exact, len(extracted)


def text_recall(text: str, truth_rows: list[Row]) -> tuple[int, int]:
    expected: Counter[str] = Counter()
    for d, _, dr, cr, bal in truth_rows:
        expected[d] += 1
        for v in (dr, cr, bal):
            if v is not None:
                expected[inr(v)] += 1
    found = Counter(text.split())
    hit = sum(min(c, found[t]) for t, c in expected.items())
    return hit, sum(expected.values())


def library_texts(path: Path) -> dict[str, tuple[str, int]]:
    import pdfplumber
    import pypdfium2 as pdfium
    from pypdf import PdfReader

    out = {}
    t0 = time.perf_counter()
    with pdfplumber.open(path) as pdf:
        txt = "\n".join(p.extract_text() or "" for p in pdf.pages)
    out["pdfplumber extract_text"] = (txt, ms(t0))
    t0 = time.perf_counter()
    txt = "\n".join(p.extract_text() or "" for p in PdfReader(path).pages)
    out["pypdf extract_text"] = (txt, ms(t0))
    t0 = time.perf_counter()
    doc = pdfium.PdfDocument(str(path))
    txt = "\n".join(doc[i].get_textpage().get_text_range() for i in range(len(doc)))
    doc.close()
    out["pypdfium2 get_text_range"] = (txt, ms(t0))
    return out


def largest_decoded_stream(path: Path) -> tuple[int, str]:
    """Largest Flate-decoded stream in the file, measured with a streaming decoder (never whole in memory)."""
    from pypdf import PdfReader
    from pypdf.generic import StreamObject

    r = PdfReader(path)
    best, what = 0, ""
    for i in range(1, int(r.trailer["/Size"])):
        try:
            o = r.get_object(i)
        except Exception:
            continue
        if not isinstance(o, StreamObject):
            continue
        raw = o._data
        filt = o.get("/Filter")
        filters = (
            [] if filt is None else [str(f) for f in (filt if isinstance(filt, list) else [filt])]
        )
        if filters[:1] == ["/ASCII85Decode"]:
            from pypdf.filters import ASCII85Decode

            raw = ASCII85Decode.decode(raw)
            filters = filters[1:]
        if filters == ["/FlateDecode"]:
            d = zlib.decompressobj()
            total, view = 0, memoryview(raw)
            for k in range(0, len(raw), 1 << 20):
                total += len(d.decompress(view[k : k + (1 << 20)]))
            total += len(d.flush())
        elif not filters:
            total = len(raw)
        else:
            continue
        if total > best:
            best, what = total, str(o.get("/Subtype", "content"))
    return best, what


def pdfium_text_objects(path: Path) -> list[tuple]:
    import ctypes

    import pypdfium2 as pdfium
    import pypdfium2.raw as c

    doc = pdfium.PdfDocument(str(path))
    page = doc[0]
    tp = page.get_textpage()
    objs = list(page.get_objects())
    paths = []
    for z, o in enumerate(objs):
        if o.type == c.FPDF_PAGEOBJ_PATH:
            rgba = [ctypes.c_uint() for _ in range(4)]
            c.FPDFPageObj_GetFillColor(o.raw, *[ctypes.byref(v) for v in rgba])
            paths.append((z, tuple(round(v) for v in o.get_bounds()), tuple(v.value for v in rgba)))
    rows = []
    for z, o in enumerate(objs):
        if o.type != c.FPDF_PAGEOBJ_TEXT:
            continue
        n = c.FPDFTextObj_GetText(o.raw, tp.raw, None, 0)
        buf = ctypes.create_string_buffer(n)
        c.FPDFTextObj_GetText(o.raw, tp.raw, ctypes.cast(buf, ctypes.POINTER(c.FPDF_WCHAR)), n)
        text = buf.raw[: max(n - 2, 0)].decode("utf-16-le", "replace")
        token = next((t for t, _ in TRICKS if text.startswith(t)), None)
        if token is None:
            continue
        mode = c.FPDFTextObj_GetTextRenderMode(o.raw)
        rgba = [ctypes.c_uint() for _ in range(4)]
        c.FPDFPageObj_GetFillColor(o.raw, *[ctypes.byref(v) for v in rgba])
        left, bottom, right, top = (round(v) for v in o.get_bounds())
        clip = c.FPDFPageObj_GetClipPath(o.raw)
        clip_box = "-"
        if clip:
            xs, ys = [], []
            for i in range(c.FPDFClipPath_CountPaths(clip)):
                for j in range(c.FPDFClipPath_CountPathSegments(clip, i)):
                    seg = c.FPDFClipPath_GetPathSegment(clip, i, j)
                    x, y = ctypes.c_float(), ctypes.c_float()
                    c.FPDFPathSegment_GetPoint(seg, ctypes.byref(x), ctypes.byref(y))
                    xs.append(round(x.value))
                    ys.append(round(y.value))
            if xs:
                clip_box = (min(xs), min(ys), max(xs), max(ys))
        over = [
            f"z{pz} fill{prgba[:3]}"
            for pz, (pl, pb, pr, pt), prgba in paths
            if pz > z and pl <= left and pr >= min(right, left + 50) and pb <= bottom and pt >= top
        ]
        rows.append(
            (
                token,
                z,
                mode,
                tuple(v.value for v in rgba),
                (left, bottom, right, top),
                clip_box,
                ", ".join(over) or "-",
            )
        )
    tp.close()
    doc.close()
    return rows


def section(title: str) -> None:
    print(f"\n## {title}\n")


def main() -> None:
    import importlib.metadata as md

    import pdfplumber
    import pypdf
    import pypdf.filters

    tmp = Path(tempfile.mkdtemp(prefix="s1_"))
    try:
        print("# Spike S1 results")
        print(
            f"\npdfplumber {pdfplumber.__version__}, pdfminer.six {md.version('pdfminer.six')}, "
            f"pypdf {pypdf.__version__}, pypdfium2 {md.version('pypdfium2')}, "
            f"reportlab {md.version('reportlab')}, Pillow {md.version('Pillow')}, Python {sys.version.split()[0]}"
        )

        truth = ground_truth_rows(range(1, 11))
        truth_t = [(d, dr, cr, bal) for d, _, dr, cr, bal in truth]
        ruled, unruled = tmp / "ruled.pdf", tmp / "unruled.pdf"
        render_statement(ruled, truth, ruled=True)
        render_statement(unruled, truth, ruled=False)

        # ---- 1. text
        section(f"1. Plain text: recall of date and amount tokens ({len(truth)} rows, 6 pages)")
        print("| Library | ruled: tokens found | unruled: tokens found | ms (ruled, 6 pages) |")
        print("|---|---|---|---|")
        tr, tu = library_texts(ruled), library_texts(unruled)
        for name in tr:
            h1, n1 = text_recall(tr[name][0], truth)
            h2, n2 = text_recall(tu[name][0], truth)
            print(f"| {name} | {h1}/{n1} | {h2}/{n2} | {tr[name][1]} |")

        # ---- 2. tables
        section("2. Table rows: exact (date, debit, credit, balance) matches against ground truth")
        import pdfplumber as pp

        results = []
        for label, path, settings in [
            ("ruled, extract_tables lines (default)", ruled, {}),
            (
                "ruled, extract_tables text",
                ruled,
                {"vertical_strategy": "text", "horizontal_strategy": "text"},
            ),
            ("unruled, extract_tables lines (default)", unruled, {}),
            (
                "unruled, extract_tables text",
                unruled,
                {"vertical_strategy": "text", "horizontal_strategy": "text"},
            ),
        ]:
            rows: list[tuple] = []
            t0 = time.perf_counter()
            with pp.open(path) as pdf:
                for page in pdf.pages:
                    for table in page.extract_tables(settings):
                        rows += parse_table_rows(table, header_index(table))
            results.append((label, *score(rows, truth_t), ms(t0)))
        for label, path in [
            ("ruled, words + header columns", ruled),
            ("unruled, words + header columns", unruled),
        ]:
            rows = []
            t0 = time.perf_counter()
            with pp.open(path) as pdf:
                for page in pdf.pages:
                    rows += words_layout_rows(page)
            results.append((label, *score(rows, truth_t), ms(t0)))
        print("| Method | exact rows | rows emitted | truth rows | ms |")
        print("|---|---|---|---|---|")
        for label, exact, emitted, t in results:
            print(f"| {label} | {exact} | {emitted} | {len(truth_t)} | {t} |")

        # ---- 3. per-character attributes and hidden-text exposure
        section(
            "3. Per-character attributes on the hidden-text fixture (does the library expose the signal?)"
        )
        tricks = tmp / "tricks.pdf"
        render_tricks(tricks)
        import pypdfium2 as pdfium
        from pypdf import PdfReader

        pypdf_txt = PdfReader(tricks).pages[0].extract_text() or ""
        doc = pdfium.PdfDocument(str(tricks))
        pdfium_txt = doc[0].get_textpage().get_text_range()
        doc.close()
        with pp.open(tricks) as pdf:
            page = pdf.pages[0]
            chars = page.chars
            keys = sorted(chars[0].keys()) if chars else []
            plumber_txt = "".join(c["text"] for c in chars)
            rects = page.rects
            by_token: dict[str, dict] = {}
            for token, _ in TRICKS:
                start = plumber_txt.find(token)
                by_token[token] = chars[start] if start >= 0 else {}
        print(f"pdfplumber char keys: `{', '.join(keys)}`\n")
        print(
            f"pdfplumber rects on the page: {len(rects)} (fill colours: {sorted({str(r['non_stroking_color']) for r in rects})})\n"
        )
        control = by_token["T01NORMAL"]
        skip = {
            "text",
            "x0",
            "x1",
            "y0",
            "y1",
            "top",
            "bottom",
            "doctop",
            "matrix",
            "adv",
            "width",
            "height",
            "page_number",
        }
        print(
            "| Token | Trick | pypdf text | pypdfium2 text | pdfplumber char | fill colour | size | keys that differ from control |"
        )
        print("|---|---|---|---|---|---|---|---|")
        for token, desc in TRICKS:
            ch = by_token[token]
            norm = lambda v: round(v, 3) if isinstance(v, float) else v  # noqa: E731
            diff = sorted(
                k for k in keys if k not in skip and ch and norm(ch.get(k)) != norm(control.get(k))
            )
            print(
                f"| {token} | {desc} | {'yes' if token in pypdf_txt else 'no'} | {'yes' if token in pdfium_txt else 'no'} "
                f"| {'yes' if ch else 'no'} | {ch.get('non_stroking_color', '-')} | {round(ch['size'], 2) if ch else '-'} "
                f"| {', '.join(diff) or '-'} |"
            )
        ch = by_token["T06OFFPAGE"]
        if ch:
            print(
                f"\nT06OFFPAGE char x0 = {round(ch['x0'])} (page width {PAGE_W}): position exposed, outside the page box."
            )
        ch = by_token["T09HSCALE"]
        if ch:
            print(
                f"T09HSCALE char width = {round(ch['width'], 3)} pt vs control {round(control['width'], 3)} pt."
            )

        print(
            "\n### 3b. The same page through pypdfium2 page objects (drawing order, render mode, clip)\n"
        )
        print(
            "| Token | z-order | render mode | fill RGBA | text bbox (l, b, r, t) | clip bbox | later filled path over it |"
        )
        print("|---|---|---|---|---|---|---|")
        for row in pdfium_text_objects(tricks):
            print("| " + " | ".join(str(v) for v in row) + " |")

        # ---- 4. rotation and broken encoding
        section("4. Rotation and broken encoding")
        rot, nomap = tmp / "rot.pdf", tmp / "nomap.pdf"
        render_rotations(rot)
        render_no_tounicode(nomap)
        print("| Fixture | pdfplumber | pypdf | pypdfium2 | pdfplumber detail |")
        print("|---|---|---|---|---|")
        for label, path, page_no, needle in [
            ("/Rotate 90 on an upright page", rot, 0, "12,345.67"),
            ("text drawn rotated 90 in the content", rot, 1, "76,543.21"),
            ("TrueType subset, /ToUnicode removed", nomap, 0, "45,678.90"),
        ]:
            with pp.open(path) as pdf:
                pg = pdf.pages[page_no]
                t_pl = pg.extract_text() or ""
                upright = Counter(c["upright"] for c in pg.chars)
                detail = f"rotation={pg.rotation}, upright chars={dict(upright)}, cid tokens={t_pl.count('(cid:')}"
            t_py = PdfReader(path).pages[page_no].extract_text() or ""
            d = pdfium.PdfDocument(str(path))
            t_pd = d[page_no].get_textpage().get_text_range()
            d.close()
            f = lambda t: "found" if needle in t else "NOT found"  # noqa: E731
            print(f"| {label} | {f(t_pl)} | {f(t_py)} | {f(t_pd)} | {detail} |")
        with pp.open(nomap) as pdf:
            sample = (pdf.pages[0].extract_text() or "")[:60]
        print(
            f"\npdfplumber output for the no-ToUnicode line (first 60 chars, fake text): `{sample!r}`"
        )

        # ---- 5. scan pages (no text layer) and decoded image sizes
        section("5. Scan pages: text-layer detection and decoded image stream sizes (A4)")
        print(
            "| Raster | pixels | pdfplumber chars | file size | largest decoded stream | pypdf get_data() on it |"
        )
        print("|---|---|---|---|---|---|")
        scan_files = {}
        for dpi, mode in [(300, "L"), (300, "RGB"), (600, "L"), (600, "RGB")]:
            path = tmp / f"scan_{dpi}_{mode}.pdf"
            w, h = render_scan_page(path, dpi, mode)
            scan_files[(dpi, mode)] = path
            with pp.open(path) as pdf:
                n_chars = len(pdf.pages[0].chars)
            size, _ = largest_decoded_stream(path)
            r = PdfReader(path)
            img = r.pages[0]["/Resources"]["/XObject"]
            outcome = "ok"
            for v in img.values():
                try:
                    v.get_object().get_data()
                except Exception as e:
                    outcome = type(e).__name__
            print(
                f"| {dpi} dpi {mode} | {w}x{h} | {n_chars} | {mib(path.stat().st_size)} | {size:,} B ({mib(size)}) | {outcome} |"
            )
        print(
            f"\npypdf 7.2.0 built-in caps: { {k: getattr(pypdf.filters, k) for k in dir(pypdf.filters) if k.isupper() and 'MAX' in k} }"
        )

        # ---- 6. a 300-page statement (max_pages) in a child process with the real limits
        section(
            f"6. 300-page statement in a child process (RLIMIT_AS {mib(MEM_BYTES)}, timeout {TIMEOUT_S} s)"
        )
        big = tmp / "big.pdf"
        render_statement(big, truth, ruled=True, pages=300)
        rb = PdfReader(big)
        size, what = largest_decoded_stream(big)
        print(
            f"File {mib(big.stat().st_size)}, objects (trailer /Size) {int(rb.trailer['/Size']) - 1:,}, "
            f"largest decoded stream {size:,} B ({what}).\n"
        )
        print("| Task | outcome | chars/words/pixels returned | ms | peak RSS MiB |")
        print("|---|---|---|---|---|")
        for task in (
            "plumber_words",
            "plumber_words_tables",
            "plumber_text",
            "plumber_text_close",
            "pypdf_text",
            "pdfium_text",
        ):
            print(fmt_child(run_child(task, big)))
        print("\nScan page rendering at 300 dpi (the OCR input), same limits:\n")
        print("| Task | outcome | chars/words/pixels returned | ms | peak RSS MiB |")
        print("|---|---|---|---|---|")
        for key in [(300, "RGB"), (600, "RGB")]:
            r = run_child("pdfium_render", scan_files[key])
            r["task"] = f"pdfium_render {key[0]} dpi {key[1]} source"
            print(fmt_child(r))

        # ---- 7. object floods (max_pdf_objects)
        section("7. Object floods (`max_pdf_objects`), classic xref table, same limits")
        print("| Objects | file size | task | outcome | ms | peak RSS MiB |")
        print("|---|---|---|---|---|---|")
        for n in (10_000, 200_000, 500_000):
            path = tmp / f"flood_{n}.pdf"
            write_object_flood(path, n)
            for task in ("plumber_text", "pypdf_text", "pypdf_resolve_all", "pdfium_text"):
                r = run_child(task, path)
                outcome = "ok" if r["ok"] else r["err"]
                print(
                    f"| {n:,} | {mib(path.stat().st_size)} | {task} | {outcome} | {r['ms']:,} | {r['rss'] // 1024:,} |"
                )
            path.unlink()

        # ---- 8. Flate bomb (max_decompressed_stream_bytes)
        section("8. Flate bomb: one content stream of spaces, same limits")
        print(
            "| Decoded size | compressed size | task | outcome | chars returned | ms | peak RSS MiB |"
        )
        print("|---|---|---|---|---|---|---|")
        for decoded in (50 * 1024**2, 200 * 1024**2, 1024 * 1024**2):
            path = tmp / f"bomb_{decoded}.pdf"
            comp = write_flate_bomb(path, decoded)
            for task in ("plumber_text", "pypdf_text", "pdfium_text"):
                r = run_child(task, path)
                outcome = "ok" if r["ok"] else r["err"]
                print(
                    f"| {mib(decoded)} | {comp:,} B | {task} | {outcome} | {r['n']} | {r['ms']:,} | {r['rss'] // 1024:,} |"
                )
            path.unlink()

        # ---- 9. library logging on corrupt input
        section("9. Library logging on corrupt input (does document content reach a log record?)")
        canary = "SYNCANARY-LOG-LEAK-7731"
        from reportlab.pdfgen import canvas

        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=(PAGE_W, PAGE_H), invariant=1, pageCompression=0)
        c.drawString(72, 700, f"{canary} 11,111.11")
        c.showPage()
        c.save()
        good = buf.getvalue()
        i = good.find(b"stream")
        broken_obj = (
            good[: i + 10] + b") ) ] >> garbage " + canary.encode() + b" <<" + good[i + 10 :]
        )
        no_xref = good[: good.rfind(b"xref")] + b"%%EOF\n"
        truncated = good[: len(good) * 6 // 10]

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
        print(
            "| Input | library | records (all levels) | WARNING+ | loggers | canary in a record |"
        )
        print("|---|---|---|---|---|---|")
        for label, data in [
            ("garbage inside a content stream", broken_obj),
            ("xref removed", no_xref),
            ("truncated at 60 %", truncated),
        ]:
            for lib in ("pdfplumber", "pypdf", "pypdfium2"):
                cap.records.clear()
                try:
                    if lib == "pdfplumber":
                        with pp.open(io.BytesIO(data)) as pdf:
                            for pg in pdf.pages:
                                pg.extract_text()
                    elif lib == "pypdf":
                        for pg in PdfReader(io.BytesIO(data)).pages:
                            pg.extract_text()
                    else:
                        d = pdfium.PdfDocument(data)
                        for k in range(len(d)):
                            d[k].get_textpage().get_text_range()
                except Exception:
                    pass
                recs = cap.records
                leak = any(canary in r.getMessage() for r in recs)
                warn = sum(1 for r in recs if r.levelno >= logging.WARNING)
                names = sorted({r.name.split(".")[0] for r in recs})
                print(
                    f"| {label} | {lib} | {len(recs)} | {warn} | {', '.join(names) or '-'} | {'YES' if leak else 'no'} |"
                )
        root.removeHandler(cap)
        root.setLevel(logging.WARNING)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--child":
        child_main(sys.argv[2], sys.argv[3])
    else:
        main()
