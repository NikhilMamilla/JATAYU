"""Spike S4: does a layout-profile approach extract bank transactions reliably from two synthetic layouts?

Throw-away code (spikes/hansika/README.md). Never imported by src/. All fixtures are generated here with reportlab
from obviously fake data (seeded `random.Random` rows and the canonical synthetic scenarios), in a temporary
directory; nothing binary is committed and no real document is used. Money is integer paise throughout.

Two profiled layouts (L1 ruled two-column, L2 unruled single amount with Dr/Cr) are parsed by a profile parser and by
the generic fallback; a third, unprofiled layout (L3) is parsed by the generic fallback only. Every extracted row is
compared field by field with the generator's exact values, and stage 7 balance validation runs on the extracted
values. The questions: how many rows come out exactly right, does anything come out wrong without a balance break,
and when does the generic fallback accept or refuse.

Run from the repository root:
    docker compose -f docker/docker-compose.yml run --rm dev python spikes/hansika/s4_bank_tables/run.py
"""

from __future__ import annotations

import difflib
import random
import re
import shutil
import statistics
import sys
import tempfile
import time
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))

import pdfplumber  # noqa: E402
from reportlab.pdfbase.pdfmetrics import stringWidth  # noqa: E402
from reportlab.pdfgen import canvas  # noqa: E402

RIGHT_ROLES = {"debit", "credit", "amount", "balance"}
COLUMN_MODE = {"profile": "header", "fixed": "fixed x, 3 pt", "edge": "header, edge join"}

# --------------------------------------------------------------------------------------------- data


@dataclass(frozen=True)
class Txn:
    txn_date: date
    value_date: date | None
    direction: str  # "DR" | "CR"
    amount: int  # paise, > 0
    balance: int  # paise, may be negative (overdraft)
    narration: str
    ref: str


@dataclass(frozen=True)
class Info:
    """Zero-amount information row: printed, not a transaction (B27)."""

    txn_date: date
    narration: str
    balance: int


@dataclass
class Statement:
    name: str
    opening: int
    rows: list  # Txn | Info, printed order
    period: tuple[date, date]
    account_masked: str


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


MONTHS = ["APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC", "JAN", "FEB", "MAR"]


def narration_for(rng: random.Random, kind: str, d: date) -> tuple[str, str, str]:
    """(direction, narration, ref). All names are SYN- placeholders."""
    p = rng.randint(1, 60)
    n12 = str(rng.randrange(10**11, 10**12))
    ref = f"SYNR{rng.randrange(10**7, 10**8)}" if rng.random() < 0.5 else ""
    if kind == "neft_cr":
        return (
            "CR",
            f"NEFT CR SALES INV SYN-PARTY-{p:03d} SYN-INV-{d.year}-{rng.randint(1, 9999):04d}",
            ref,
        )
    if kind == "neft_dr":
        return "DR", f"NEFT DR SUPPLIER PAYMENT SYN-VENDOR-{p:03d}", ref
    if kind == "upi_dr":
        return "DR", f"UPI/DR/{n12}/SYN-SHOP-{p:03d}/OFFICE PANTRY AND SUNDRY ITEMS", ""
    if kind == "imps_cr":
        return "CR", f"IMPS/CR/{n12}/SYN-PARTY-{p:03d}", ref
    if kind == "cash":
        return "CR", f"CASH DEP SYN BRANCH {p:03d}", ""
    if kind == "chq":
        chq = f"{rng.randrange(10**5, 10**6)}"
        return "CR", f"CHQ DEP {chq} SYN CLEARING", chq
    if kind == "atm":
        return "DR", f"ATM WDL SYN ATM {rng.randint(1, 9999):04d}", ""
    if kind == "rev":
        return "CR", f"REV UPI/DR/{n12} REVERSAL OF FAILED TXN", ""
    if kind == "empty":
        return "DR", "", ""
    if kind == "longtoken":
        return (
            "CR",
            f"IMPS-SYN{rng.randrange(10**19, 10**20)}-SYNPARTYVERYLONGCOUNTERPARTYNAMEWITHOUTANYSPACES",
            ref,
        )
    if kind == "longtext":
        mon = MONTHS[(d.month - 4) % 12]
        return (
            "CR",
            f"BY TRANSFER-NEFT*SYNB0000{p:03d}*SYN-PARTY-{p:03d}*SALES PROCEEDS FOR {mon} {d.year} "
            "AGAINST MULTIPLE INVOICES AS PER LEDGER",
            ref,
        )
    raise ValueError(kind)


KINDS = [
    ("neft_cr", 4),
    ("neft_dr", 4),
    ("upi_dr", 3),
    ("imps_cr", 2),
    ("cash", 2),
    ("chq", 1),
    ("atm", 2),
    ("rev", 1),
    ("empty", 1),
    ("longtoken", 1),
    ("longtext", 1),
]


def make_statement(
    seed: int, n: int, overdraft: bool = False, max_day: int | None = None
) -> Statement:
    rng = random.Random(seed)
    bal = (
        rng.randint(10_000_00, 2_00_000_00) if overdraft else rng.randint(1_00_000_00, 50_00_000_00)
    )
    opening = bal
    d = date(2025, 4, 1)
    rows: list = []
    kinds, weights = zip(*KINDS)

    def bump(x: date) -> date:
        while max_day is not None and x.day > max_day:
            x += timedelta(days=1)
        return x

    for _ in range(n):
        d = bump(d + timedelta(days=rng.choice([0, 0, 1, 1, 2, 3])))
        vd = bump(d + timedelta(days=rng.choice([0, 0, 0, 1])))
        if rng.random() < 0.02:
            rows.append(Info(d, "MIN BAL CHARGES WAIVED", bal))
            continue
        direction, narr, ref = narration_for(rng, rng.choices(kinds, weights)[0], d)
        amount = rng.choice(
            [
                rng.randint(100, 99_999),
                rng.randint(1_00_000, 9_99_999_99),
                rng.randint(10_00_000_00, 2_50_00_000_00),
            ]
        )
        if direction == "DR" and not overdraft and amount > bal:
            amount = max(100, bal // 3)
        if overdraft:
            # an OD account hovering around zero: big credits only when deep in debit, big debits when in credit
            if direction == "DR" and bal - amount < -50_00_000_00:
                direction = "CR"
            elif direction == "CR" and bal > 5_00_000_00:
                direction = "DR"
        bal += amount if direction == "CR" else -amount
        rows.append(Txn(d, vd, direction, amount, bal, narr, ref))
    end = max(d, vd)
    return Statement(
        f"seed {seed}{' overdraft' if overdraft else ''}",
        opening,
        rows,
        (date(2025, 4, 1), max(end, date(2025, 4, 30))),
        f"XXXXXXXX{(seed * 1111) % 10000:04d}",
    )


def scenario_statements() -> list[Statement]:
    """Canonical synthetic scenarios A, B (three statements) and C, rendered as printed rows."""
    from synthetic.scenarios.circular import build_scenario_b
    from synthetic.scenarios.clean import build_scenario_a
    from synthetic.scenarios.hidden_instruction import build_scenario_c

    out = []
    for tag, build in (("A", build_scenario_a), ("B", build_scenario_b), ("C", build_scenario_c)):
        bundle, _ = build(1)
        for k, s in enumerate(bundle.bank_statements):
            rows = [
                Txn(
                    t.txn_date,
                    t.value_date or t.txn_date,
                    t.direction,
                    t.amount_paise,
                    t.balance_after_paise,
                    t.narration,
                    "",
                )
                for t in s.transactions
            ]
            out.append(
                Statement(
                    f"scenario {tag} #{k + 1}",
                    s.opening_balance_paise,
                    rows,
                    (s.period_start, s.period_end),
                    f"XXXXXXXX{1000 + k:04d}",
                )
            )
    return out


def tampered(st: Statement) -> Statement:
    """One printed amount changed by Rs 1,000; balances left as printed (B8)."""
    rows = list(st.rows)
    k = next(i for i, r in enumerate(rows) if i >= 10 and isinstance(r, Txn))
    rows[k] = replace(rows[k], amount=rows[k].amount + 1_000_00)
    return Statement(st.name + " tampered", st.opening, rows, st.period, st.account_masked)


def deleted(st: Statement) -> Statement:
    """One transaction row removed (B1)."""
    rows = list(st.rows)
    k = next(i for i, r in enumerate(rows) if i >= 10 and isinstance(r, Txn))
    del rows[k]
    return Statement(st.name + " row deleted", st.opening, rows, st.period, st.account_masked)


# --------------------------------------------------------------------------------------------- layouts


@dataclass(frozen=True)
class Col:
    role: str
    label: str
    x0: float
    x1: float


@dataclass(frozen=True)
class Layout:
    name: str
    bank: str
    pagesize: tuple[float, float]
    font: str
    bold: str
    size: float
    pitch: float
    cols: tuple[Col, ...]
    date_fmt: str
    amount_style: str  # TWO_COLUMN | ONE_COLUMN_DRCR
    balance_style: str  # sign | suffix
    ruled: bool
    repeat_header: bool
    bf_cf: bool
    opening_label: str
    closing_label: str | None  # closing marker row; None -> L1 summary block
    opening_dated: bool
    footer: str  # "of" -> "Page x of y"; "plain" -> "Page x"

    def col(self, role: str) -> Col | None:
        return next((c for c in self.cols if c.role == role), None)


L1 = Layout(
    "L1 ruled, two amount columns",
    "SYNTHETIC BANK ONE",
    (595, 842),
    "Helvetica",
    "Helvetica-Bold",
    7.5,
    11,
    (
        Col("date", "Date", 24, 74),
        Col("narration", "Narration", 74, 234),
        Col("ref", "Chq./Ref.No.", 234, 304),
        Col("value_date", "Value Dt", 304, 354),
        Col("debit", "Withdrawal Amt.", 354, 424),
        Col("credit", "Deposit Amt.", 424, 494),
        Col("balance", "Closing Balance", 494, 571),
    ),
    "%d/%m/%Y",
    "TWO_COLUMN",
    "sign",
    ruled=True,
    repeat_header=True,
    bf_cf=False,
    opening_label="OPENING BALANCE",
    closing_label=None,
    opening_dated=True,
    footer="of",
)

L2 = Layout(
    "L2 unruled, amount + Dr/Cr",
    "SYNTHETIC BANK TWO",
    (842, 595),
    "Times-Roman",
    "Times-Bold",
    8.5,
    12,
    (
        Col("date", "Txn Date", 30, 90),
        Col("value_date", "Value Date", 90, 150),
        Col("narration", "Description", 150, 470),
        Col("amount", "Amount (INR)", 470, 570),
        Col("drcr", "Dr/Cr", 570, 610),
        Col("balance", "Balance (INR)", 610, 720),
    ),
    "%d-%b-%y",
    "ONE_COLUMN_DRCR",
    "suffix",
    ruled=False,
    repeat_header=True,
    bf_cf=True,
    opening_label="OPENING BALANCE",
    closing_label="CLOSING BALANCE",
    opening_dated=False,
    footer="of",
)

L3 = Layout(
    "L3 unprofiled, Courier, header on page 1 only",
    "SYNTHETIC BANK THREE",
    (595, 842),
    "Courier",
    "Courier-Bold",
    7.5,
    11,
    (
        Col("date", "Posting Date", 24, 94),
        Col("narration", "Particulars", 94, 304),
        Col("debit", "Debit", 304, 389),
        Col("credit", "Credit", 389, 474),
        Col("balance", "Balance", 474, 571),
    ),
    "%d.%m.%Y",
    "TWO_COLUMN",
    "sign",
    ruled=False,
    repeat_header=False,
    bf_cf=False,
    opening_label="Opening Balance",
    closing_label="Closing Balance",
    opening_dated=False,
    footer="plain",
)


def shifted(lay: Layout, dx: float) -> Layout:
    return replace(lay, cols=tuple(replace(c, x0=c.x0 + dx, x1=c.x1 + dx) for c in lay.cols))


def narrowed(lay: Layout, dw: float) -> Layout:
    cols, moved = [], False
    for c in lay.cols:
        if c.role == "narration":
            cols.append(replace(c, x1=c.x1 - dw))
            moved = True
        elif moved:
            cols.append(replace(c, x0=c.x0 - dw, x1=c.x1 - dw))
        else:
            cols.append(c)
    return replace(lay, cols=tuple(cols))


# --------------------------------------------------------------------------------------------- renderer


def wrap(text: str, font: str, size: float, width: float) -> tuple[list[str], bool]:
    """Greedy wrap at spaces; a single word wider than the column is hard-broken. Returns (lines, hard_broken)."""
    if not text:
        return [""], False
    lines, cur, hard = [], "", False
    for word in text.split(" "):
        cand = f"{cur} {word}" if cur else word
        if stringWidth(cand, font, size) <= width:
            cur = cand
            continue
        if cur:
            lines.append(cur)
        cur = word
        while stringWidth(cur, font, size) > width:
            hard = True
            k = len(cur)
            while stringWidth(cur[:k], font, size) > width:
                k -= 1
            lines.append(cur[:k])
            cur = cur[k:]
    lines.append(cur)
    return lines, hard


def fmt_balance(lay: Layout, paise: int) -> str:
    if lay.balance_style == "suffix":
        return f"{inr(abs(paise))} {'Dr' if paise < 0 else 'Cr'}"
    return inr(paise)


def render(path: Path, st: Statement, lay: Layout) -> Counter:
    stats: Counter = Counter()
    W, H = lay.pagesize
    narr_col = lay.col("narration")
    assert narr_col is not None
    width = narr_col.x1 - narr_col.x0 - 6

    # logical print lines: (kind, cells, balance_after or None)
    lines: list[tuple[str, dict[str, str], int | None]] = []
    op = {"narration": lay.opening_label, "balance": fmt_balance(lay, st.opening)}
    if lay.opening_dated:
        op["date"] = st.period[0].strftime(lay.date_fmt)
    lines.append(("marker", op, st.opening))
    last_bal = st.opening
    debits = credits = 0
    for r in st.rows:
        wrapped, hard = wrap(r.narration, lay.font, lay.size, width)
        stats["hard-broken narrations"] += hard and isinstance(r, Txn)
        stats["multi-line narrations"] += len(wrapped) > 1 and isinstance(r, Txn)
        cells = {
            "date": r.txn_date.strftime(lay.date_fmt),
            "narration": wrapped[0],
            "balance": fmt_balance(lay, r.balance),
        }
        if isinstance(r, Info):
            stats["info rows"] += 1
            if lay.amount_style == "TWO_COLUMN":
                cells["debit"] = "0.00"
            else:
                cells["amount"], cells["drcr"] = "0.00", "Dr"
        else:
            stats["transactions"] += 1
            stats["negative balances"] += r.balance < 0
            if lay.col("value_date") and r.value_date:
                cells["value_date"] = r.value_date.strftime(lay.date_fmt)
            if lay.col("ref") and r.ref:
                cells["ref"] = r.ref
            if lay.amount_style == "TWO_COLUMN":
                cells["debit" if r.direction == "DR" else "credit"] = inr(r.amount)
            else:
                cells["amount"], cells["drcr"] = (
                    inr(r.amount),
                    "Dr" if r.direction == "DR" else "Cr",
                )
            if r.direction == "DR":
                debits += r.amount
            else:
                credits += r.amount
        lines.append(("first", cells, r.balance))
        lines.extend(("cont", {"narration": w}, None) for w in wrapped[1:])
        last_bal = r.balance
    if lay.closing_label:
        lines.append(
            (
                "marker",
                {"narration": lay.closing_label, "balance": fmt_balance(lay, last_bal)},
                None,
            )
        )
    else:
        lines.append(("blank", {}, None))
        lines.append(("blank", {}, None))
        for t in (
            "STATEMENT SUMMARY",
            f"Opening Balance : {inr(st.opening)}",
            f"Total Debits : {inr(debits)}",
            f"Total Credits : {inr(credits)}",
            f"Closing Balance : {inr(last_bal)}",
        ):
            lines.append(("summary", {"text": t}, None))

    header_y = {True: H - 76, False: H - 30}  # with title block / without

    def capacity(p: int) -> int:
        has_header = p == 0 or lay.repeat_header
        top = header_y[True] - lay.pitch if has_header else header_y[False]
        return int((top - 48) // lay.pitch) + 1

    # paginate
    pages: list[list] = []
    i, carried = 0, st.opening
    while i < len(lines):
        page: list = []
        if lay.bf_cf and pages:
            page.append(
                ("marker", {"narration": "Balance B/F", "balance": fmt_balance(lay, carried)}, None)
            )
        room = capacity(len(pages)) - len(page) - (1 if lay.bf_cf else 0)
        take = lines[i : i + room]
        i += len(take)
        page += take
        for kind, _, bal in take:
            if kind == "first" and bal is not None:
                carried = bal
        if lay.bf_cf and i < len(lines):
            page.append(
                ("marker", {"narration": "Balance C/F", "balance": fmt_balance(lay, carried)}, None)
            )
        pages.append(page)
    for p, page in enumerate(pages):
        first_body = next((k for k, _, _ in page if k != "marker"), None)
        stats["rows split across a page break"] += p > 0 and first_body == "cont"

    c = canvas.Canvas(str(path), pagesize=lay.pagesize, invariant=1)
    n_pages = len(pages)
    for p, page in enumerate(pages):
        has_header = p == 0 or lay.repeat_header
        if p == 0 or lay.repeat_header:
            c.setFont(lay.bold, 11)
            c.drawString(
                lay.cols[0].x0, H - 30, f"{lay.bank} - STATEMENT OF ACCOUNT (SYNTHETIC, SPIKE S4)"
            )
            c.setFont(lay.font, lay.size)
            c.drawString(
                lay.cols[0].x0, H - 44, f"Account No : {st.account_masked}   Currency : INR"
            )
            c.drawString(
                lay.cols[0].x0,
                H - 56,
                f"Statement Period : {st.period[0].strftime(lay.date_fmt)} to {st.period[1].strftime(lay.date_fmt)}",
            )
        y = header_y[True] if has_header else header_y[False] + lay.pitch
        if has_header:
            c.setFont(lay.bold, lay.size)
            for col in lay.cols:
                if col.role in RIGHT_ROLES:
                    c.drawRightString(col.x1 - 3, y, col.label)
                else:
                    c.drawString(col.x0 + 3, y, col.label)
        c.setFont(lay.font, lay.size)
        rule_ys = [y + lay.pitch - 2, y - 3.5]
        for j, (kind, cells, _) in enumerate(page):
            y -= lay.pitch
            if kind == "summary":
                c.drawString(lay.col("narration").x0 + 3, y, cells["text"])
                continue
            for col in lay.cols:
                text = cells.get(col.role)
                if not text:
                    continue
                if col.role in RIGHT_ROLES:
                    c.drawRightString(col.x1 - 3, y, text)
                else:
                    c.drawString(col.x0 + 3, y, text)
            nxt = page[j + 1][0] if j + 1 < len(page) else None
            if kind in ("first", "marker", "cont") and nxt != "cont":
                rule_ys.append(y - 3.5)
        if lay.ruled:
            c.setLineWidth(0.5)
            table_ys = [ry for ry in rule_ys if ry > 48 - 4]
            for ry in table_ys:
                c.line(lay.cols[0].x0, ry, lay.cols[-1].x1, ry)
            for x in [col.x0 for col in lay.cols] + [lay.cols[-1].x1]:
                c.line(x, table_ys[0], x, table_ys[-1])
        c.setFont(lay.font, lay.size)
        footer = f"Page {p + 1} of {n_pages}" if lay.footer == "of" else f"Page {p + 1}"
        c.drawCentredString(W / 2, 24, footer)
        c.showPage()
    c.save()
    stats["pages"] = n_pages
    return stats


# --------------------------------------------------------------------------------------------- profiles


@dataclass(frozen=True)
class Profile:
    profile_id: str
    version: int
    bank_re: str
    labels: dict[str, str]
    date_fmt: str
    amount_style: str
    balance_style: str
    repeat_header: bool
    opening_re: str
    closing_re: str | None
    bf_re: str | None
    cf_re: str | None
    summary_re: str | None
    closing_line_re: str | None
    footer_re: str
    account_re: str = r"Account No : (X{4,}\d{4})"
    period_re: str = r"Statement Period : (\S+) to (\S+)"
    fixed: tuple = ()  # (role, x0, x1) of the base layout, for the fixed-anchor variant


def profile_for(lay: Layout, pid: str, **kw) -> Profile:
    return Profile(
        profile_id=pid,
        version=1,
        bank_re=rf"^{re.escape(lay.bank)} - STATEMENT OF ACCOUNT",
        labels={c.role: c.label for c in lay.cols},
        date_fmt=lay.date_fmt,
        amount_style=lay.amount_style,
        balance_style=lay.balance_style,
        repeat_header=lay.repeat_header,
        footer_re=r"^Page \d+ of \d+$",
        fixed=tuple((c.role, c.x0, c.x1) for c in lay.cols),
        **kw,
    )


P1 = profile_for(
    L1,
    "SYN_L1_GRID_V1",
    opening_re=r"^OPENING BALANCE$",
    closing_re=None,
    bf_re=None,
    cf_re=None,
    summary_re=r"^STATEMENT SUMMARY$",
    closing_line_re=r"^Closing Balance : (\S+)$",
)
P2 = profile_for(
    L2,
    "SYN_L2_DRCR_V1",
    opening_re=r"^OPENING BALANCE$",
    closing_re=r"^CLOSING BALANCE$",
    bf_re=r"^Balance B/F$",
    cf_re=r"^Balance C/F$",
    summary_re=None,
    closing_line_re=None,
)
PROFILES = [P1, P2]

# generic fallback vocabulary (normalised: lower case, letters and digits only)
SYNONYMS = {
    "date": {"date", "txndate", "transactiondate", "postingdate", "trandate"},
    "value_date": {"valuedate", "valuedt", "valdate"},
    "narration": {"narration", "description", "particulars", "details", "remarks"},
    "ref": {"chqrefno", "chqno", "refno", "chequeno", "reference", "refnochqno"},
    "debit": {"debit", "withdrawal", "withdrawalamt", "withdrawals", "debitamount", "debitamt"},
    "credit": {"credit", "deposit", "depositamt", "deposits", "creditamount", "creditamt"},
    "amount": {"amount", "amountinr", "amt", "transactionamount"},
    "drcr": {"drcr", "crdr"},
    "balance": {"balance", "closingbalance", "balanceinr", "runningbalance"},
}
GENERIC_MARKERS = {
    "opening": r"^(opening balance|balance b/?f opening)$",
    "closing": r"^closing balance$",
    "bf": r"^(balance )?(b/f|brought forward)$",
    "cf": r"^(balance )?(c/f|carried forward)$",
}
GENERIC_FOOTER = r"^page \d+( of \d+)?$"
DATE_CANDIDATES = [
    "%d/%m/%Y",
    "%m/%d/%Y",
    "%d-%m-%Y",
    "%m-%d-%Y",
    "%d.%m.%Y",
    "%m.%d.%Y",
    "%d-%b-%y",
    "%d-%b-%Y",
    "%Y-%m-%d",
]


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


# --------------------------------------------------------------------------------------------- extraction


@dataclass
class LineRec:
    page: int
    top: float
    text: str
    kind: str  # pre | header | table
    cells: dict[str, str] = field(default_factory=dict)
    narr_x1: float | None = None
    narr_cw: float | None = None


def page_lines(page) -> list[tuple[float, list[dict]]]:
    words = page.extract_words(keep_blank_chars=False)
    words.sort(key=lambda w: (w["top"], w["x0"]))
    lines: list[tuple[float, list[dict]]] = []
    for w in words:
        if lines and abs(w["top"] - lines[-1][0]) <= 2:
            lines[-1][1].append(w)
        else:
            lines.append((w["top"], [w]))
    for _, ws in lines:
        ws.sort(key=lambda w: w["x0"])
    return lines


def find_labels(words: list[dict], labels: dict[str, str]) -> dict[str, tuple[float, float]] | None:
    """Profile header: every label must appear as consecutive words, exactly."""
    texts = [w["text"] for w in words]
    spans = {}
    for role, label in labels.items():
        parts = label.split(" ")
        for i in range(len(texts) - len(parts) + 1):
            if texts[i : i + len(parts)] == parts:
                spans[role] = (words[i]["x0"], words[i + len(parts) - 1]["x1"])
                break
        else:
            return None
    return spans


def generic_labels(words: list[dict]) -> dict[str, tuple[float, float]] | None:
    """Generic header: greedy longest run of consecutive words that is a known synonym; every word must be used.

    (Run 1 clustered words by x gaps instead; that merged "Amount (INR)" and "Dr/Cr", 6 pt apart, on every L2 page.)
    """
    spans: dict[str, tuple[float, float]] = {}
    i = 0
    while i < len(words):
        for n in (4, 3, 2, 1):
            key = norm(" ".join(w["text"] for w in words[i : i + n]))
            role = next((r for r, syn in SYNONYMS.items() if key in syn), None)
            if role and role not in spans and i + n <= len(words):
                spans[role] = (words[i]["x0"], words[i + n - 1]["x1"])
                i += n
                break
        else:
            return None
    ok_amounts = {"debit", "credit"} <= spans.keys() or {"amount", "drcr"} <= spans.keys()
    if {"date", "narration", "balance"} <= spans.keys() and ok_amounts:
        return spans
    return None


def bounds_from_spans(spans: dict[str, tuple[float, float]]) -> list[tuple[str, float, float]]:
    order = sorted(spans.items(), key=lambda kv: kv[1][0])
    cuts = []
    for (ra, (_, a1)), (_, (b0, _)) in zip(order, order[1:]):
        cuts.append(a1 + 2 if ra in RIGHT_ROLES else b0 - 2)
    lo = [-1e9, *cuts]
    hi = [*cuts, 1e9]
    return [(role, lo[i], hi[i]) for i, (role, _) in enumerate(order)]


def fixed_bounds(fixed: tuple, tol: float = 3.0) -> list[tuple[str, float, float]]:
    return [(role, x0 - tol, x1 + tol) for role, x0, x1 in fixed]


def assign(
    words: list[dict],
    bounds: list[tuple[str, float, float]],
    right_edges: dict[str, float] | None = None,
) -> tuple[dict[str, str], float | None, float | None]:
    """Word -> column by its centre between the cuts. With `right_edges` (header label x1 of right-aligned columns),
    a word whose right edge lines up with such a label (within 3 pt) goes to that column first, however wide it is.
    Also returns the narration's last-word x1 and that word's average character width (for the edge join rule)."""
    cells: dict[str, list[str]] = {}
    narr_x1 = narr_cw = None
    for w in words:
        role = None
        if right_edges:
            role = next((r for r, x1 in right_edges.items() if abs(w["x1"] - x1) <= 3), None)
        if role is None:
            cx = (w["x0"] + w["x1"]) / 2
            role = next((r for r, lo, hi in bounds if lo <= cx < hi), "_outside")
        cells.setdefault(role, []).append(w["text"])
        if role == "narration":
            narr_x1, narr_cw = w["x1"], (w["x1"] - w["x0"]) / max(1, len(w["text"]))
    return {k: " ".join(v) for k, v in cells.items()}, narr_x1, narr_cw


def extract(
    path: Path, mode: str, profile: Profile | None = None, align: bool = False
) -> tuple[list[LineRec], Counter]:
    """mode: 'profile' (header-anchored), 'fixed' (profile x-anchors, 3 pt tolerance) or 'generic'.
    align: right-aligned columns also claim words whose right edge lines up with their header label."""
    recs: list[LineRec] = []
    errs: Counter = Counter()
    bounds = None
    right_edges = None
    with pdfplumber.open(str(path)) as pdf:
        for pno, page in enumerate(pdf.pages):
            lines = page_lines(page)
            page.close()
            h = None
            for i, (_, ws) in enumerate(lines):
                spans = find_labels(ws, profile.labels) if mode != "generic" else generic_labels(ws)
                if spans:
                    h = i
                    bounds = (
                        fixed_bounds(profile.fixed) if mode == "fixed" else bounds_from_spans(spans)
                    )
                    if align:
                        right_edges = {r: x1 for r, (_, x1) in spans.items() if r in RIGHT_ROLES}
                    break
            if h is None:
                if bounds is None:
                    errs["no header found"] += 1
                    return recs, errs
                if mode != "generic" and profile.repeat_header:
                    errs["page without the profile header"] += 1
            for i, (top, ws) in enumerate(lines):
                text = " ".join(w["text"] for w in ws)
                if h is not None and i < h:
                    recs.append(LineRec(pno, top, text, "pre"))
                elif h is not None and i == h:
                    recs.append(LineRec(pno, top, text, "header"))
                else:
                    cells, nx1, ncw = assign(ws, bounds, right_edges)
                    narr_hi = next((hi for role, _, hi in bounds if role == "narration"), None)
                    if nx1 is not None and narr_hi is not None and nx1 > narr_hi:
                        nx1 = None  # a word straddling the narration cut (e.g. a summary line) is not a column edge
                    recs.append(LineRec(pno, top, text, "table", cells, nx1, ncw))
    return recs, errs


# --------------------------------------------------------------------------------------------- assembly

AMT_RE = re.compile(
    r"^(?:\d{1,2},(?:\d{2},)*\d{3}|\d{1,3})\.\d{2}$"
)  # Indian grouping, exactly 2 decimals


def paise(s: str, signed: bool = False) -> int | None:
    s = s.strip()
    neg = signed and s.startswith("-")
    core = s[1:] if neg else s
    if not AMT_RE.match(core):
        return None
    v = int(core.replace(",", "").replace(".", ""))
    return -v if neg else v


def balance_value(s: str, style: str) -> int | None:
    if style in ("suffix", "any"):
        m = re.fullmatch(r"(\S+) (Cr|Dr|CR|DR)", s.strip())
        if m:
            v = paise(m[1])
            return None if v is None else (-v if m[2].lower() == "dr" else v)
    if style in ("sign", "any"):
        return paise(s, signed=True)
    return None


def parse_date(s: str, fmt: str) -> date | None:
    try:
        return datetime.strptime(s, fmt).date()
    except ValueError:
        return None


@dataclass
class Spec:
    profile_id: str
    date_fmt: str
    amount_style: str
    balance_style: str
    markers: dict[str, str]  # opening/closing/bf/cf -> regex
    flags: int
    footer_re: str
    summary_re: str | None = None
    closing_line_re: str | None = None
    gap_end: bool = False
    join: str = "space"  # "space": continuation joined with one space; "edge": no space if the previous line
    # reached the narration column's right edge (within one character), i.e. the word was hard-broken


def spec_from_profile(p: Profile) -> Spec:
    markers = {
        k: v
        for k, v in {
            "opening": p.opening_re,
            "closing": p.closing_re,
            "bf": p.bf_re,
            "cf": p.cf_re,
        }.items()
        if v
    }
    return Spec(
        p.profile_id,
        p.date_fmt,
        p.amount_style,
        p.balance_style,
        markers,
        0,
        p.footer_re,
        p.summary_re,
        p.closing_line_re,
    )


@dataclass
class Parsed:
    txns: list[Txn] = field(default_factory=list)
    infos: int = 0
    opening: int | None = None
    closing: int | None = None
    carried_mismatch: int = 0
    carried_ok: int = 0
    headers: int = 0
    ignored_after_table: int = 0
    errors: Counter = field(default_factory=Counter)


def assemble(recs: list[LineRec], spec: Spec) -> Parsed:
    out = Parsed()
    in_summary = False
    # the last printed row (transaction or info row); continuation lines belong to it, even across page breaks
    # and B/F / C/F lines
    pending: dict | None = None
    right_edge = max(
        (r.narr_x1 for r in recs if r.kind == "table" and r.narr_x1 is not None), default=None
    )

    def flush():
        nonlocal pending
        if pending is not None and not pending.get("_info"):
            out.txns.append(Txn(**{k: v for k, v in pending.items() if not k.startswith("_")}))
        pending = None

    # per-page pitch for the generic table-end rule
    ended_pages: set[int] = set()
    prev_top: dict[int, float] = {}
    pitches: dict[int, float] = {}
    if spec.gap_end:
        by_page: dict[int, list[float]] = {}
        for r in recs:
            if r.kind == "table":
                by_page.setdefault(r.page, []).append(r.top)
        for p, tops in by_page.items():
            diffs = [b - a for a, b in zip(tops, tops[1:])]
            pitches[p] = statistics.median(diffs) if diffs else 0

    for r in recs:
        if r.kind == "header":
            out.headers += 1
            prev_top[r.page] = r.top
            continue
        if r.kind == "pre":
            continue
        if re.match(spec.footer_re, r.text, spec.flags):
            continue
        if spec.gap_end:
            if r.page in ended_pages:
                out.ignored_after_table += 1
                continue
            if (
                r.page in prev_top
                and pitches.get(r.page)
                and r.top - prev_top[r.page] > 2.5 * pitches[r.page]
            ):
                ended_pages.add(r.page)
                out.ignored_after_table += 1
                continue
            prev_top[r.page] = r.top
        if spec.summary_re and re.match(spec.summary_re, r.text):
            flush()
            in_summary = True
            continue
        if in_summary:
            m = re.match(spec.closing_line_re, r.text) if spec.closing_line_re else None
            if m:
                out.closing = balance_value(m[1], "sign")
            continue
        cells = r.cells
        narr = cells.get("narration", "")
        has_amount = any(cells.get(k) for k in ("debit", "credit", "amount", "drcr"))
        marker = next((k for k, rx in spec.markers.items() if re.match(rx, narr, spec.flags)), None)
        if marker and not has_amount and cells.get("balance"):
            bal = balance_value(cells["balance"], spec.balance_style)
            if bal is None:
                out.errors["marker balance unparseable"] += 1
            elif marker == "opening":
                out.opening = bal
            elif marker == "closing":
                out.closing = bal
            else:
                last = (
                    pending["balance"]
                    if pending and not pending.get("_info")
                    else (out.txns[-1].balance if out.txns else out.opening)
                )
                if bal == last:
                    out.carried_ok += 1
                else:
                    out.carried_mismatch += 1
            continue
        if cells.get("_outside"):
            out.errors["text outside every column"] += 1
        dtext = cells.get("date", "")
        if dtext:
            d = parse_date(dtext, spec.date_fmt)
            if d is None:
                out.errors["date unparseable"] += 1
                flush()
                continue
            flush()
            bal = balance_value(cells.get("balance", ""), spec.balance_style)
            if bal is None:
                out.errors["balance missing or unparseable"] += 1
                continue
            if spec.amount_style == "TWO_COLUMN":
                dr, cr = cells.get("debit", ""), cells.get("credit", "")
                if bool(dr) == bool(cr):
                    out.errors["both or neither amount column"] += 1
                    continue
                amt, direction = paise(dr or cr), "DR" if dr else "CR"
            else:
                amt = paise(cells.get("amount", ""))
                mark = cells.get("drcr", "").upper()
                if mark not in ("DR", "CR"):
                    out.errors["Dr/Cr marker missing"] += 1
                    continue
                direction = mark
            if amt is None:
                out.errors["amount unparseable"] += 1
                continue
            if amt == 0:
                out.infos += 1
                pending = {"_info": True, "_x1": r.narr_x1, "_cw": r.narr_cw, "narration": narr}
                continue
            vtext = cells.get("value_date", "")
            vd = parse_date(vtext, spec.date_fmt) if vtext else None
            if vtext and vd is None:
                out.errors["value date unparseable"] += 1
            pending = {
                "txn_date": d,
                "value_date": vd,
                "direction": direction,
                "amount": amt,
                "balance": bal,
                "narration": narr,
                "ref": cells.get("ref", ""),
                "_x1": r.narr_x1,
                "_cw": r.narr_cw,
            }
            continue
        # no date: continuation (narration only) or unexplained
        other = {k for k, v in cells.items() if v and k not in ("narration", "ref")}
        if other:
            out.errors["undated line with values"] += 1
            continue
        if pending is None:
            out.errors["continuation with no transaction"] += 1
            continue
        if narr:
            hard = (
                spec.join == "edge"
                and pending.get("_x1") is not None
                and right_edge is not None
                and right_edge - pending["_x1"] < (pending.get("_cw") or 0)
            )
            sep = "" if hard else " "
            pending["narration"] = f"{pending['narration']}{sep}{narr}".strip()
            pending["_x1"], pending["_cw"] = r.narr_x1, r.narr_cw
        if cells.get("ref"):
            pending["ref"] = f"{pending.get('ref', '')} {cells['ref']}".strip()
    flush()
    return out


def generic_spec(recs: list[LineRec]) -> tuple[Spec | None, str]:
    """Decide date format and amount/balance style from the document itself; refuse when it cannot decide."""
    header_roles = set()
    for r in recs:
        if r.kind == "table":
            header_roles |= {k for k, v in r.cells.items() if v}
    amount_style = "TWO_COLUMN" if {"debit", "credit"} & header_roles else "ONE_COLUMN_DRCR"
    body = [
        r for r in recs if r.kind == "table" and not re.match(GENERIC_FOOTER, r.text, re.IGNORECASE)
    ]
    dates = [r.cells["date"] for r in body if r.cells.get("date")]
    dates += [r.cells["value_date"] for r in body if r.cells.get("value_date")]
    fits = [f for f in DATE_CANDIDATES if dates and all(parse_date(d, f) for d in dates)]
    if not fits:
        return None, "no single date format fits every date cell"
    if len(fits) > 1:
        return None, f"ambiguous date format ({' / '.join(fits)})"
    markers = GENERIC_MARKERS
    return (
        Spec(
            "GENERIC",
            fits[0],
            amount_style,
            "any",
            markers,
            re.IGNORECASE,
            GENERIC_FOOTER,
            gap_end=True,
        ),
        "",
    )


def balance_check(p: Parsed) -> tuple[int, int, bool | None]:
    """(rows checked, breaks, closing ok). Exact to the paisa."""
    prev, breaks, checked = p.opening, 0, 0
    for t in p.txns:
        if prev is not None:
            checked += 1
            if prev + (t.amount if t.direction == "CR" else -t.amount) != t.balance:
                breaks += 1
        prev = t.balance
    closing_ok = None if p.closing is None or not p.txns else p.closing == p.txns[-1].balance
    return checked, breaks, closing_ok


def row_status(p: Parsed) -> list[str]:
    """Per extracted transaction: pass, BREAK, or unverifiable (no previous balance)."""
    out, prev = [], p.opening
    for t in p.txns:
        if prev is None:
            out.append("unverifiable")
        else:
            out.append(
                "pass"
                if prev + (t.amount if t.direction == "CR" else -t.amount) == t.balance
                else "BREAK"
            )
        prev = t.balance
    return out


# --------------------------------------------------------------------------------------------- scoring

FIELDS = ("txn_date", "value_date", "direction", "amount", "balance", "ref", "narration")


def truth_rows(st: Statement, lay: Layout) -> list[Txn]:
    out = []
    for r in st.rows:
        if isinstance(r, Txn):
            out.append(
                replace(
                    r,
                    value_date=r.value_date if lay.col("value_date") else None,
                    ref=r.ref if lay.col("ref") else "",
                )
            )
    return out


def score(truth: list[Txn], got: list[Txn], status: list[str] | None = None) -> Counter:
    """Field-by-field comparison. With `status`, also counts rows that are wrong, extra or missing and yet raise no
    balance break on that row or the next one ("silent")."""
    sc: Counter = Counter()
    sm = difflib.SequenceMatcher(None, truth, got, autojunk=False)

    def silent(j: int) -> bool:
        if status is None:
            return False
        here = status[j] == "pass" if j < len(status) else True
        nxt = status[j + 1] == "pass" if j + 1 < len(status) else True
        return here and nxt

    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            sc["exact"] += i2 - i1
        elif tag == "replace" and i2 - i1 == j2 - j1:
            for off, (a, b) in enumerate(zip(truth[i1:i2], got[j1:j2])):
                bad = [f for f in FIELDS if getattr(a, f) != getattr(b, f)]
                for f in bad:
                    if f == "narration" and a.narration.replace(" ", "") == b.narration.replace(
                        " ", ""
                    ):
                        sc["narration: whitespace only"] += 1
                    else:
                        sc[f"{f} wrong"] += 1
                if any(f not in ("narration",) for f in bad) or (
                    "narration" in bad
                    and a.narration.replace(" ", "") != b.narration.replace(" ", "")
                ):
                    sc["rows with a substantive error"] += 1
                    sc["silent"] += silent(j1 + off)
                else:
                    sc["rows differing only in narration whitespace"] += 1
        else:
            sc["missing"] += i2 - i1
            sc["extra"] += j2 - j1
            if status is not None:
                sc["silent"] += sum(silent(j) for j in range(j1, j2))
                if i2 > i1 and j1 < len(status) and status[j1] == "pass":
                    sc["silent"] += (
                        i2 - i1
                    )  # the row after a missing block passes: the gap is not seen
    return sc


# --------------------------------------------------------------------------------------------- main


def main() -> None:
    import importlib.metadata as md

    print("# Spike S4 results")
    print(
        f"\npdfplumber {md.version('pdfplumber')}, reportlab {md.version('reportlab')}, Python {sys.version.split()[0]}"
    )
    tmp = Path(tempfile.mkdtemp(prefix="s4_"))
    try:
        base = [make_statement(s, 150) for s in range(1, 6)] + [
            make_statement(6, 150, overdraft=True)
        ]
        base += scenario_statements()
        variants = {
            "base": (lambda lay: lay, lambda st: st),
            "columns shifted +9 pt": (lambda lay: shifted(lay, 9), lambda st: st),
            "columns shifted +25 pt": (lambda lay: shifted(lay, 25), lambda st: st),
            "narration column 60 pt narrower": (lambda lay: narrowed(lay, 60), lambda st: st),
            "one amount tampered": (lambda lay: lay, tampered),
            "one row deleted": (lambda lay: lay, deleted),
        }
        expected_breaks = {"one amount tampered": 1, "one row deleted": 1}

        # ---- fixtures
        print("\n## 1. Fixtures\n")
        print(
            f"{len(base)} statements per layout and variant: seeds 1-5 (150 generated rows each), seed 6 (overdraft), "
            "and the canonical scenarios A, B (3 statements) and C."
        )
        fixture_rows = []
        results = []
        for lay, prof in ((L1, P1), (L2, P2)):
            for vname, (lay_fn, st_fn) in variants.items():
                vl = lay_fn(lay)
                agg: Counter = Counter()
                timing = []
                for k, st0 in enumerate(base):
                    st = st_fn(st0) if len(st0.rows) > 12 else st0
                    if st is st0 and vname in expected_breaks:
                        agg["statements too short for the variant (skipped)"] += 1
                        continue
                    pdf = tmp / f"{prof.profile_id}_{k}.pdf"
                    fs = render(pdf, st, vl)
                    if vname == "base":
                        fixture_rows.append((lay.name, fs))
                    truth = truth_rows(st, vl)
                    modes = ["profile"]
                    if vname in ("base", "columns shifted +9 pt", "columns shifted +25 pt"):
                        modes.append("fixed")
                    if vname in ("base", "narration column 60 pt narrower"):
                        modes.append("edge")
                    for mode in modes:
                        t0 = time.perf_counter()
                        recs, errs = extract(pdf, "profile" if mode == "edge" else mode, prof)
                        spec = spec_from_profile(prof)
                        if mode == "edge":
                            spec.join = "edge"
                        parsed = assemble(recs, spec)
                        ms = (time.perf_counter() - t0) * 1000
                        sc = score(truth, parsed.txns, row_status(parsed))
                        checked, breaks, closing_ok = balance_check(parsed)
                        key = (lay.name, vname, mode)
                        r = results_get(results, key)
                        r["docs"] += 1
                        r["pages"] += fs["pages"]
                        r["truth rows"] += len(truth)
                        r["info rows printed"] += fs["info rows"]
                        r["info rows skipped"] += parsed.infos
                        r["rows split across a page break"] += fs["rows split across a page break"]
                        r["multi-line narrations"] += fs["multi-line narrations"]
                        r["hard-broken narrations"] += fs["hard-broken narrations"]
                        for kk, v in sc.items():
                            r[kk] += v
                        r["balance breaks"] += breaks
                        r["expected breaks"] += expected_breaks.get(vname, 0)
                        r["opening read correctly"] += parsed.opening == st.opening
                        last = truth[-1].balance if truth else st.opening
                        r["closing read correctly"] += parsed.closing == last
                        r["carried-balance lines ok"] += parsed.carried_ok
                        r["carried-balance mismatches"] += parsed.carried_mismatch
                        for kk, v in (errs + parsed.errors).items():
                            r[f"error: {kk}"] += v
                        if mode == "profile":
                            timing.append(ms / fs["pages"])
                        if vname == "base" and mode == "profile":
                            meta = " ".join(x.text for x in recs if x.kind == "pre" and x.page == 0)
                            am = re.search(prof.account_re, meta)
                            pm = re.search(prof.period_re, meta)
                            ok = (
                                am is not None
                                and am[1] == st.account_masked
                                and pm is not None
                                and parse_date(pm[1], prof.date_fmt) == st.period[0]
                                and parse_date(pm[2], prof.date_fmt) == st.period[1]
                            )
                            r["account and period read correctly"] += ok
                    for kk, v in agg.items():
                        results_get(results, (lay.name, vname, "profile"))[kk] = v
                if timing:
                    results_get(results, (lay.name, vname, "profile"))["ms per page (median)"] = (
                        round(statistics.median(timing))
                    )

        fx: dict[str, Counter] = {}
        for name, fs in fixture_rows:
            fx.setdefault(name, Counter()).update(fs)
        print(
            "\n| Layout | pages | transactions | info rows (0.00) | multi-line narrations | hard-broken long tokens | rows split across a page break | negative balances |"
        )
        print("|---|---|---|---|---|---|---|---|")
        for name, fs in fx.items():
            print(
                f"| {name} | {fs['pages']} | {fs['transactions']} | {fs['info rows']} | {fs['multi-line narrations']} | "
                f"{fs['hard-broken narrations']} | {fs['rows split across a page break']} | {fs['negative balances']} |"
            )

        # ---- 2. profile parser
        print("\n## 2. Profile parser (header-anchored columns unless noted)\n")
        print(
            "| Layout | Variant | Columns | docs | truth rows | exact | substantive errors | narration whitespace only | "
            "missing | extra | wrong, missing or extra rows with no break (silent) | balance breaks (expected) | opening ok | closing ok | info rows skipped (printed) | parse errors | ms/page |"
        )
        print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for (lname, vname, mode), r in results:
            errs = {k[7:]: v for k, v in r.items() if k.startswith("error: ") and v}
            err_s = "; ".join(f"{k} {v}" for k, v in errs.items()) or "0"
            print(
                f"| {lname} | {vname} | {COLUMN_MODE[mode]} | {r['docs']} | {r['truth rows']} | "
                f"{r['exact']} | {r['rows with a substantive error']} | {r['rows differing only in narration whitespace']} | "
                f"{r['missing']} | {r['extra']} | {r['silent']} | {r['balance breaks']} ({r['expected breaks']}) | {r['opening read correctly']}/{r['docs']} | "
                f"{r['closing read correctly']}/{r['docs']} | {r['info rows skipped']} ({r['info rows printed']}) | {err_s} | "
                f"{r.get('ms per page (median)', '-')} |"
            )
        print("\nField errors (rows aligned one to one):\n")
        for (lname, vname, mode), r in results:
            fe = {k: v for k, v in r.items() if k.endswith(" wrong") and v}
            if fe:
                print(
                    f"- {lname} / {vname} / {mode}: "
                    + ", ".join(f"{k} {v}" for k, v in sorted(fe.items()))
                )
        for (lname, vname, mode), r in results:
            if vname == "base" and mode == "profile":
                print(
                    f"- {lname}: account number and period read correctly from the header block in "
                    f"{r['account and period read correctly']}/{r['docs']} statements; carried-balance lines "
                    f"ok {r['carried-balance lines ok']}, mismatched {r['carried-balance mismatches']}."
                )

        # ---- 3. profile matching
        print("\n## 3. Profile matching (page 1: bank line and every header label)\n")
        st = base[0]
        docs = {}
        for lay in (L1, L2, L3):
            pdf = tmp / f"match_{lay.bank[-3:]}.pdf"
            render(pdf, st, lay)
            docs[lay.name] = pdf
        print("| Document | " + " | ".join(p.profile_id for p in PROFILES) + " |")
        print("|---|" + "---|" * len(PROFILES))
        for name, pdf in docs.items():
            with pdfplumber.open(str(pdf)) as d:
                pg = d.pages[0]
                lines = page_lines(pg)
                text = "\n".join(" ".join(w["text"] for w in ws) for _, ws in lines)
                pg.close()
            cells = []
            for p in PROFILES:
                bank = re.search(p.bank_re, text, re.MULTILINE) is not None
                hdr = any(find_labels(ws, p.labels) for _, ws in lines)
                cells.append(
                    "MATCH"
                    if bank and hdr
                    else f"no (bank {'yes' if bank else 'no'}, header {'yes' if hdr else 'no'})"
                )
            print(f"| {name} | " + " | ".join(cells) + " |")

        # ---- 4. generic fallback
        print("\n## 4. Generic fallback (accepted only if every row passes the balance check)\n")
        amb = [make_statement(s, 150, max_day=12) for s in range(11, 14)]
        cases = [
            ("L1", "base", L1, base),
            ("L2", "base", L2, base),
            ("L3 (no profile)", "base", L3, base),
            (
                "L3 (no profile)",
                "one amount tampered",
                L3,
                [tampered(s) for s in base if len(s.rows) > 12],
            ),
            (
                "L3 (no profile)",
                "one row deleted",
                L3,
                [deleted(s) for s in base if len(s.rows) > 12],
            ),
            ("L3 with dd/mm/yyyy, every day <= 12", "base", replace(L3, date_fmt="%d/%m/%Y"), amb),
        ]
        print(
            "| Layout | Variant | Amount columns | docs | accepted | refused: reason (docs) | parse-error lines in refused docs | "
            "rows in accepted docs | exact | substantive errors in accepted docs (silent) | narration whitespace only | "
            "closing balance found and equal |"
        )
        print("|---|---|---|---|---|---|---|---|---|---|---|---|")
        for lname, vname, lay, sts in cases:
            for align in (False, True):
                acc = 0
                reasons: Counter = Counter()
                perr: Counter = Counter()
                agg: Counter = Counter()
                for k, st in enumerate(sts):
                    pdf = tmp / f"gen_{k}.pdf"
                    render(pdf, st, lay)
                    recs, errs = extract(pdf, "generic", align=align)
                    if errs:
                        reasons[next(iter(errs))] += 1
                        continue
                    spec, why = generic_spec(recs)
                    if spec is None:
                        reasons[why] += 1
                        continue
                    parsed = assemble(recs, spec)
                    _, breaks, closing_ok = balance_check(parsed)
                    if parsed.errors:
                        reasons["parse errors"] += 1
                        perr.update(parsed.errors)
                        continue
                    if parsed.opening is None:
                        reasons["no opening balance"] += 1
                        continue
                    if breaks:
                        reasons["balance break"] += 1
                        continue
                    if closing_ok is False:
                        reasons["closing mismatch"] += 1
                        continue
                    acc += 1
                    agg["closing"] += closing_ok is True
                    truth = truth_rows(st, lay)
                    sc = score(truth, parsed.txns, row_status(parsed))
                    agg["rows"] += len(truth)
                    agg["exact"] += sc["exact"]
                    agg["subst"] += (
                        sc["rows with a substantive error"] + sc["missing"] + sc["extra"]
                    )
                    agg["ws"] += sc["rows differing only in narration whitespace"]
                    agg["silent"] += sc["silent"]
                rs = "; ".join(f"{k} ({v})" for k, v in reasons.items()) or "-"
                ps = "; ".join(f"{k} {v}" for k, v in perr.items()) or "-"
                print(
                    f"| {lname} | {vname} | {'cuts + right-edge alignment' if align else 'header cuts'} | {len(sts)} | {acc} | "
                    f"{rs} | {ps} | {agg['rows']} | {agg['exact']} | {agg['subst']} ({agg['silent']}) | {agg['ws']} | "
                    f"{agg['closing']}/{acc} |"
                )

        # ---- 5. scale
        print("\n## 5. Time on a long statement (profile parser, pdfplumber words + assembly)\n")
        big = make_statement(99, 3000)
        print(
            "| Layout | pages | transactions | exact | narration whitespace only | substantive errors | total s | ms per page |"
        )
        print("|---|---|---|---|---|---|---|---|")
        for lay, prof in ((L1, P1), (L2, P2)):
            pdf = tmp / f"big_{prof.profile_id}.pdf"
            fs = render(pdf, big, lay)
            t0 = time.perf_counter()
            recs, errs = extract(pdf, "profile", prof)
            parsed = assemble(recs, spec_from_profile(prof))
            secs = time.perf_counter() - t0
            sc = score(truth_rows(big, lay), parsed.txns)
            print(
                f"| {lay.name} | {fs['pages']} | {fs['transactions']} | {sc['exact']} | "
                f"{sc['rows differing only in narration whitespace']} | "
                f"{sc['rows with a substantive error'] + sc['missing'] + sc['extra']} | {secs:.1f} | "
                f"{secs * 1000 / fs['pages']:.0f} |"
            )

        # ---- 6. narration joins
        print("\n## 6. Narration joins over the base statements (profile parser, header columns)\n")
        print(
            "| Layout | Join rule | narrations | exact | space inserted inside a word | space lost between words | other |"
        )
        print("|---|---|---|---|---|---|---|")
        examples: dict[str, list] = {}
        for lay, prof in ((L1, P1), (L2, P2)):
            for join in ("space", "edge"):
                cnt: Counter = Counter()
                for k, st in enumerate(base):
                    pdf = tmp / f"join_{k}.pdf"
                    render(pdf, st, lay)
                    recs, _ = extract(pdf, "profile", prof)
                    spec = spec_from_profile(prof)
                    spec.join = join
                    parsed = assemble(recs, spec)
                    for a, b in zip(truth_rows(st, lay), parsed.txns):
                        cnt["n"] += 1
                        if a.narration == b.narration:
                            cnt["exact"] += 1
                        elif a.narration.replace(" ", "") != b.narration.replace(" ", ""):
                            cnt["other"] += 1
                        elif len(b.narration) > len(a.narration):
                            cnt["inserted"] += 1
                            examples.setdefault(f"{join}: inserted", []).append(
                                (a.narration, b.narration)
                            )
                        else:
                            cnt["lost"] += 1
                            examples.setdefault(f"{join}: lost", []).append(
                                (a.narration, b.narration)
                            )
                print(
                    f"| {lay.name} | {join} | {cnt['n']} | {cnt['exact']} | {cnt['inserted']} | {cnt['lost']} | {cnt['other']} |"
                )
        for key, ex in examples.items():
            a, b = ex[0]
            print(f"- {key}: printed `{a}` -> rejoined `{b}`")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def results_get(results: list, key: tuple) -> Counter:
    for k, v in results:
        if k == key:
            return v
    c: Counter = Counter()
    results.append((key, c))
    return c


if __name__ == "__main__":
    main()
