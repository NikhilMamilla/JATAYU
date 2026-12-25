"""Render a canonical GSTR-3B `GstReturn` as a PDF in a second synthetic layout, shaped like the public form.

Owner: Sathwik (Fri 25 Dec 2026). Test tool, not production code: it makes the PDFs that the GST-3B
parser is tested against, with known ground truth. Claim, always: this is a layout we draw ourselves
("SYNTHETIC GST RETURN TWO"), modelled on the tables of the public GSTR-3B form; it is not a copy of a
portal download and nothing here says that a real return reads this way.

The layout, P1 (A4 landscape, a table never splits across pages, SYNTHETIC on every page):
- a header: Year, Period (months of the financial year), Frequency (our addition: the public form
  shows only the period), 1. GSTIN (masked), 2(a) legal name, 2(b) trade name, 2(c) ARN, 2(d) date of ARN;
- 3.1 outward supplies, rows (a) to (e), columns total taxable value, integrated, central, state/UT
  tax and cess. Row (a) is the taxable value of the contract;
- 3.1.1 supplies notified under section 9(5), 3.2 inter-State supplies to unregistered persons,
  4 eligible ITC, 5 exempt and non-GST inward supplies, 5.1 interest and late fee: drawn with
  made-up values the contract does not carry (zeros, and ITC as three fifths of each tax);
- 6.1 payment of tax: (A) other than reverse charge and (B) reverse charge, one row per tax.

Rules, as in the G1 renderer:
- Synthetic data only. The GSTIN printed is eleven `X` plus four digits derived from `gstin_hash`;
  the ARN is made from the hash too and is never a real one.
- Deterministic: the same return and variant give the same bytes (reportlab `invariant=1`).
- Money text comes from the bank renderer's `inr`, never from the parser. No `float`.
- A field that is `None` prints an empty cell. Filing status FILED prints an ARN, NOT_FILED prints
  "Not filed" in the ARN row, UNKNOWN prints neither ARN row. No `filed_on` prints no date of ARN.
- 6.1 always prints the ORIGINAL tax payable, as a real return would. CLEAN prints every value as it
  is; TAMPERED changes one value of table 3.1 by `tamper_delta_paise`; DELETED leaves one cell of
  table 3.1 empty; HIDDEN_TEXT is CLEAN plus one line of white text. A changed tax then disagrees
  with 6.1. The public form prints no total of the taxable values, so a changed taxable value has
  nothing to disagree with (a known miss of this layout, written down in its pull request).
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from datetime import date

from reportlab.pdfgen import canvas

from saakshya.contracts.parsed import GstReturn
from synthetic.renderers.bank_statement import inr
from synthetic.renderers.gst_return import AMOUNT_FIELDS, Variant, masked_gstin

LABEL = "SYNTHETIC GST RETURN TWO"
TITLE = f"{LABEL} - FORM GSTR-3B (SYNTHETIC)"
NOTICE = "SYNTHETIC: made-up data for testing, not a return filed by anybody"
LAYOUT_NAME = "P1 public-form tables 3.1 to 6.1, A4 landscape"
DATE_FORMAT = "%d/%m/%Y"
CURRENCY_LINE = "(Amounts in INR)"

PAGE_W, PAGE_H = 842, 595
FONT, BOLD, SIZE, PITCH = "Helvetica", "Helvetica-Bold", 7, 11
LEFT, RIGHT = 24, 818
TOP, BOTTOM = PAGE_H - 30, 52
WHITE = (1, 1, 1)
DEFAULT_TAMPER_DELTA_PAISE = 1_000_000  # Rs 10,000
TAX_ROLES = ("igst", "cgst", "sgst", "cess")
MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
ZERO = inr(0)

# header rows: label printed at LEFT, value at VALUE_X
VALUE_X = 260
GSTIN_LABEL = "1. GSTIN"
LEGAL_LABEL = "2(a). Legal name of the registered person"
TRADE_LABEL = "2(b). Trade name, if any"
ARN_LABEL = "2(c). ARN"
ARN_DATE_LABEL = "2(d). Date of ARN"
NOT_FILED = "Not filed"

# section titles, printed exactly so
S31 = "3.1 Details of Outward Supplies and inward supplies liable to reverse charge"
S311 = "3.1.1 Details of Supplies notified under section 9(5) of the CGST Act, 2017"
S32 = "3.2 Of the supplies shown in 3.1 (a), inter-State supplies to unregistered persons, composition taxable persons and UIN holders"
S4 = "4. Eligible ITC"
S5 = "5. Values of exempt, nil-rated and non-GST inward supplies"
S51 = "5.1 Interest and Late fee payable"
S61 = "6.1 Payment of tax"
SECTIONS = (S31, S311, S32, S4, S5, S51, S61)

Column = tuple[str, str, int, int]  # role, header label, x0, x1

COLUMNS_31: tuple[Column, ...] = (
    ("nature", "Nature of Supplies", 24, 324),
    ("taxable", "Total Taxable value", 324, 426),
    ("igst", "Integrated Tax", 426, 528),
    ("cgst", "Central Tax", 528, 630),
    ("sgst", "State/UT Tax", 630, 732),
    ("cess", "Cess", 732, 818),
)
COLUMNS_311: tuple[Column, ...] = (("nature", "Description", 24, 324), *COLUMNS_31[1:])
COLUMNS_32: tuple[Column, ...] = (
    ("nature", "Nature of Supplies", 24, 324),
    ("place", "Place of Supply (State/UT)", 324, 528),
    ("taxable", "Total Taxable value", 528, 630),
    ("igst", "Amount of Integrated Tax", 630, 818),
)
COLUMNS_TAX: tuple[Column, ...] = (
    ("nature", "Details", 24, 426),
    ("igst", "Integrated Tax", 426, 528),
    ("cgst", "Central Tax", 528, 630),
    ("sgst", "State/UT Tax", 630, 732),
    ("cess", "Cess", 732, 818),
)
COLUMNS_51: tuple[Column, ...] = (("nature", "Description", 24, 426), *COLUMNS_TAX[1:])
COLUMNS_5: tuple[Column, ...] = (
    ("nature", "Nature of supplies", 24, 426),
    ("inter", "Inter-State supplies", 426, 630),
    ("intra", "Intra-State supplies", 630, 818),
)
COLUMNS_61: tuple[Column, ...] = (
    ("nature", "Description", 24, 124),
    ("payable", "Tax payable", 124, 214),
    ("itc_igst", "Integrated Tax", 214, 300),
    ("itc_cgst", "Central Tax", 300, 386),
    ("itc_sgst", "State/UT Tax", 386, 472),
    ("itc_cess", "Cess", 472, 558),
    ("cash", "Tax paid in cash", 558, 650),
    ("interest", "Interest paid in cash", 650, 740),
    ("late_fee", "Late fee paid in cash", 740, 818),
)
ITC_SPAN = ("Paid through ITC", 214, 558)

# table 3.1: printed label, contract field in the taxable column, contract fields by tax role
ROW_A = "(a) Outward taxable supplies (other than zero rated, nil rated and exempted)"
ROW_B = "(b) Outward taxable supplies (zero rated)"
ROW_C = "(c) Other outward supplies (nil rated, exempted)"
ROW_D = "(d) Inward supplies (liable to reverse charge)"
ROW_E = "(e) Non-GST outward supplies"
TABLE_31: tuple[tuple[str, str | None, dict[str, str]], ...] = (
    (ROW_A, "taxable_outward_paise", {r: f"{r}_paise" for r in TAX_ROLES}),
    (ROW_B, "zero_rated_paise", {}),
    (ROW_C, "nil_exempt_paise", {}),
    (ROW_D, None, {}),
    (ROW_E, "non_gst_paise", {}),
)
TAX_ROW_LABELS = {
    "igst": "Integrated Tax",
    "cgst": "Central Tax",
    "sgst": "State/UT Tax",
    "cess": "Cess",
}
PART_A = "(A) Other than reverse charge"
PART_B = "(B) Reverse charge"


@dataclass(frozen=True, slots=True)
class Rendered:
    pdf: bytes
    variant: Variant
    printed: dict[str, str]
    """Contract amount field -> the text printed in its table 3.1 cell (absent: the cell is empty)."""
    payable: dict[str, str]
    """6.1 (A) tax payable by tax role, as printed (the original sums)."""
    header: dict[str, str]
    """`gstin`, `legal_name`, `year`, `period`, `frequency`, `arn`, `filed_on`: the printed text."""
    changed_field: str | None
    hidden_text: str | None
    pages: int


def financial_year(start: date) -> tuple[int, str]:
    """The financial year a date is in: (first calendar year, printed text such as `2025-26`)."""
    first = start.year if start.month >= 4 else start.year - 1
    return first, f"{first}-{(first + 1) % 100:02d}"


def _fy_month(day: date) -> int:
    """April is 0, March is 11."""
    return (day.month - 4) % 12


def _last_day(year: int, month: int) -> date:
    following = date(year + month // 12, month % 12 + 1, 1)
    return date.fromordinal(following.toordinal() - 1)


def period_text(gst: GstReturn) -> tuple[str, str]:
    """(year text, period text) for a period of whole months inside one financial year."""
    start, end = gst.period.start, gst.period.end
    first, year = financial_year(start)
    if (
        start.day != 1
        or end != _last_day(end.year, end.month)
        or financial_year(end)[0] != first
        or _fy_month(end) < _fy_month(start)
    ):
        raise ValueError("this layout prints a period of whole months inside one financial year")
    if start.month == end.month and start.year == end.year:
        return year, MONTHS[start.month - 1]
    return year, f"{MONTHS[start.month - 1]} - {MONTHS[end.month - 1]}"


def arn(gst: GstReturn) -> str:
    """A made-up ARN: `AA`, two digits of the state slot, the month and year, seven digits from the hash."""
    end = gst.period.end
    return f"AA{int(gst.gstin_hash[8:10], 16) % 38:02d}{end.month:02d}{end.year % 100:02d}{int(gst.gstin_hash[10:18], 16) % 10_000_000:07d}"


def _values(
    gst: GstReturn, variant: Variant, field: str | None, delta: int
) -> tuple[dict[str, int], str | None]:
    values = {name: getattr(gst, name) for name in AMOUNT_FIELDS if getattr(gst, name) is not None}
    if variant not in (Variant.TAMPERED, Variant.DELETED):
        if field is not None:
            raise ValueError("field is only for TAMPERED and DELETED")
        return values, None
    if field not in values:
        raise ValueError("field must name an amount the return prints")
    if variant is Variant.TAMPERED:
        values[field] += delta
        if values[field] < 0:
            raise ValueError("the tampered value would be negative")
    else:
        del values[field]
    return values, field


def _itc(tax: int) -> int:
    """Made-up ITC: three fifths of the tax, whole paise."""
    return tax * 3 // 5


# ------------------------------------------------------------------------------------ blocks
# A block is a list of drawing steps, each one line high. Steps: ("text", x, text, bold),
# ("row", columns, cells, bold), ("header", columns), ("span", label, x0, x1), ("rule_start",),
# ("rule_end", columns), ("gap",).

Step = tuple[object, ...]


def _table(
    title: str,
    columns: tuple[Column, ...],
    rows: list[dict[str, str]],
    *,
    span: tuple[str, int, int] | None = None,
) -> list[Step]:
    steps: list[Step] = [("text", LEFT, title, True)]
    if span is not None:
        steps.append(("span", *span))
    steps += [("header", columns), ("rule_start",)]
    steps += [("row", columns, cells, False) for cells in rows]
    steps += [("rule_end", columns), ("gap",)]
    return steps


def _blocks(
    gst: GstReturn,
    header: dict[str, str],
    printed: dict[str, str],
    payable: dict[str, int],
) -> list[list[Step]]:
    head: list[Step] = [
        ("text", LEFT, f"Year : {header['year']}", False),
        ("text", LEFT, f"Period : {header['period']}", False),
        ("text", LEFT, f"Frequency : {header['frequency']}", False),
        ("pair", GSTIN_LABEL, header["gstin"]),
        ("pair", LEGAL_LABEL, header.get("legal_name", "")),
        ("pair", TRADE_LABEL, ""),
    ]
    if "arn" in header:
        head.append(("pair", ARN_LABEL, header["arn"]))
    if "filed_on" in header:
        head.append(("pair", ARN_DATE_LABEL, header["filed_on"]))
    head.append(("gap",))

    rows_31: list[dict[str, str]] = []
    for label, taxable_field, tax_fields in TABLE_31:
        cells = {"nature": label}
        if taxable_field is None:  # (d) reverse charge: not in the contract, printed as zeros
            cells.update({"taxable": ZERO, **dict.fromkeys(TAX_ROLES, ZERO)})
        elif taxable_field in printed:
            cells["taxable"] = printed[taxable_field]
        for role, name in tax_fields.items():
            if name in printed:
                cells[role] = printed[name]
        rows_31.append(cells)
    zeros_31 = {"taxable": ZERO, **dict.fromkeys(TAX_ROLES, ZERO)}
    rows_311 = [
        {"nature": "(i) Taxable supplies on which electronic commerce operator pays tax u/s 9(5)", **zeros_31},
        {"nature": "(ii) Taxable supplies made by the registered person through electronic commerce operator", **zeros_31},
    ]  # fmt: skip
    rows_32 = [
        {"nature": label, "place": "-", "taxable": ZERO, "igst": ZERO}
        for label in (
            "Supplies made to Unregistered Persons",
            "Supplies made to Composition Taxable Persons",
            "Supplies made to UIN holders",
        )
    ]
    taxes = {r: getattr(gst, f"{r}_paise") for r in TAX_ROLES}
    zeros = dict.fromkeys(TAX_ROLES, ZERO)
    itc = {r: inr(_itc(v)) for r, v in taxes.items() if v is not None}
    rows_4 = [
        {"nature": "(A) ITC Available (whether in full or part)"},
        {"nature": "(1) Import of goods", **zeros},
        {"nature": "(2) Import of services", **zeros},
        {"nature": "(3) Inward supplies liable to reverse charge (other than 1 & 2 above)", **zeros},
        {"nature": "(4) Inward supplies from ISD", **zeros},
        {"nature": "(5) All other ITC", **itc},
        {"nature": "(B) ITC Reversed"},
        {"nature": "(1) As per rules 38, 42 & 43 of CGST Rules and section 17(5)", **zeros},
        {"nature": "(2) Others", **zeros},
        {"nature": "(C) Net ITC Available (A) - (B)", **itc},
        {"nature": "(D) Other Details"},
        {"nature": "(1) ITC reclaimed which was reversed under Table 4(B)(2) in earlier tax period", **zeros},
        {"nature": "(2) Ineligible ITC under section 16(4) & ITC restricted due to PoS rules", **zeros},
    ]  # fmt: skip
    rows_5 = [
        {"nature": "From a supplier under composition scheme, Exempt and Nil rated supply", "inter": ZERO, "intra": ZERO},
        {"nature": "Non GST supply", "inter": ZERO, "intra": ZERO},
    ]  # fmt: skip
    rows_51 = [
        {"nature": label, **zeros}
        for label in ("System computed Interest", "Interest Paid", "Late fee")
    ]
    rows_61: list[dict[str, str]] = [{"nature": PART_A}]
    for role in TAX_ROLES:
        cells = {"nature": TAX_ROW_LABELS[role]}
        if role in payable:
            paid_itc = _itc(payable[role])
            cells.update(
                {
                    "payable": inr(payable[role]),
                    **{f"itc_{r}": ZERO for r in TAX_ROLES},
                    f"itc_{role}": inr(paid_itc),
                    "cash": inr(payable[role] - paid_itc),
                    "interest": ZERO,
                    "late_fee": ZERO,
                }
            )
        rows_61.append(cells)
    rows_61.append({"nature": PART_B})
    for role in TAX_ROLES:
        rows_61.append(
            {
                "nature": TAX_ROW_LABELS[role],
                "payable": ZERO,
                **{f"itc_{r}": ZERO for r in TAX_ROLES},
                "cash": ZERO,
                "interest": ZERO,
                "late_fee": ZERO,
            }
        )
    return [
        head,
        _table(S31, COLUMNS_31, rows_31),
        _table(S311, COLUMNS_311, rows_311),
        _table(S32, COLUMNS_32, rows_32),
        _table(S4, COLUMNS_TAX, rows_4),
        _table(S5, COLUMNS_5, rows_5),
        _table(S51, COLUMNS_51, rows_51),
        _table(S61, COLUMNS_61, rows_61, span=ITC_SPAN),
    ]


def _pages(blocks: list[list[Step]]) -> list[list[list[Step]]]:
    """Blocks per page: the first page starts below the title and the currency line."""
    pages: list[list[list[Step]]] = [[]]
    room = (TOP - 2 * PITCH - BOTTOM) // PITCH
    left = room
    for block in blocks:
        if len(block) > left and pages[-1]:
            pages.append([])
            left = room
        if len(block) > room:
            raise ValueError("a table is taller than a page")
        pages[-1].append(block)
        left -= len(block)
    return pages


def render_gst_return_public(
    gst: GstReturn,
    variant: Variant = Variant.CLEAN,
    *,
    field: str | None = None,
    tamper_delta_paise: int = DEFAULT_TAMPER_DELTA_PAISE,
    hidden_text: str | None = None,
    payable_override: dict[str, int] | None = None,
) -> Rendered:
    """Render `gst` in the P1 layout. `field` picks the victim of TAMPERED or DELETED (a contract
    amount field the return prints); `hidden_text` is required for HIDDEN_TEXT and refused for the
    others; `payable_override` prints other 6.1 (A) tax payable figures (to test a changed total)."""
    if gst.form != "GSTR3B":
        raise ValueError("this layout prints GSTR-3B returns only")
    if (variant is Variant.HIDDEN_TEXT) != (hidden_text is not None):
        raise ValueError("hidden_text is required for HIDDEN_TEXT and only then")
    year, period = period_text(gst)
    values, changed = _values(gst, variant, field, tamper_delta_paise)
    printed = {name: inr(paise) for name, paise in values.items()}
    payable = {r: v for r in TAX_ROLES if (v := getattr(gst, f"{r}_paise")) is not None}
    payable.update(payable_override or {})
    header = {
        "gstin": masked_gstin(gst),
        **({"legal_name": gst.legal_name} if gst.legal_name else {}),
        "year": year,
        "period": period,
        "frequency": gst.filing_frequency,
    }
    if gst.filing_status == "FILED":
        header["arn"] = arn(gst)
    elif gst.filing_status == "NOT_FILED":
        header["arn"] = NOT_FILED
    if gst.filed_on is not None:
        header["filed_on"] = gst.filed_on.strftime(DATE_FORMAT)
    pages = _pages(_blocks(gst, header, printed, payable))
    pdf = _draw(pages, hidden_text)
    return Rendered(
        pdf=pdf,
        variant=variant,
        printed=printed,
        payable={r: inr(v) for r, v in payable.items()},
        header=header,
        changed_field=changed,
        hidden_text=hidden_text,
        pages=len(pages),
    )


def _draw(pages: list[list[list[Step]]], hidden_text: str | None) -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(PAGE_W, PAGE_H), invariant=1)
    for number, blocks in enumerate(pages, start=1):
        pdf.setFont(BOLD, 11)
        pdf.drawString(LEFT, TOP, TITLE)
        pdf.setFont(FONT, SIZE)
        y = TOP - 2 * PITCH
        pdf.drawString(LEFT, y + PITCH // 2, CURRENCY_LINE)
        y -= PITCH
        if number == 1 and hidden_text is not None:
            pdf.setFillColorRGB(*WHITE)
            pdf.drawString(
                LEFT, BOTTOM - 8, hidden_text
            )  # white on white: extractable, not visible
            pdf.setFillColorRGB(0, 0, 0)
        for block in blocks:
            y = _draw_block(pdf, block, y)
        pdf.setFont(FONT, SIZE)
        pdf.drawString(LEFT, 32, NOTICE)
        pdf.drawCentredString(PAGE_W // 2, 20, f"Page {number} of {len(pages)}")
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def _draw_block(pdf: canvas.Canvas, block: list[Step], y: int) -> int:
    rule_top = 0
    rows: list[int] = []
    for step in block:
        kind = step[0]
        if kind == "text":
            _, x, text, bold = step
            pdf.setFont(BOLD if bold else FONT, SIZE)
            pdf.drawString(int(str(x)), y, str(text))
        elif kind == "pair":
            _, label, value = step
            pdf.setFont(FONT, SIZE)
            pdf.drawString(LEFT, y, str(label))
            if value:
                pdf.drawString(VALUE_X, y, str(value))
        elif kind == "span":
            _, label, x0, x1 = step
            pdf.setFont(BOLD, SIZE)
            pdf.drawCentredString((int(str(x0)) + int(str(x1))) // 2, y, str(label))
        elif kind == "header":
            columns = step[1]
            assert isinstance(columns, tuple)
            pdf.setFont(BOLD, SIZE)
            _cells(pdf, columns, y, {role: label for role, label, _x0, _x1 in columns})
            rule_top = y + PITCH - 3
            rows.append(y - 4)
        elif kind == "rule_start":
            continue
        elif kind == "row":
            _, columns, cells, _bold = step
            assert isinstance(columns, tuple) and isinstance(cells, dict)
            pdf.setFont(FONT, SIZE)
            _cells(pdf, columns, y, cells)
            rows.append(y - 4)
        elif kind == "rule_end":
            columns = step[1]
            assert isinstance(columns, tuple)
            y += PITCH  # a rule takes no line of its own
            pdf.setLineWidth(1)
            for rule_y in [rule_top, *rows]:
                pdf.line(LEFT, rule_y, RIGHT, rule_y)
            for x in [c[2] for c in columns] + [RIGHT]:
                pdf.line(x, rule_top, x, rows[-1])
            rows = []
        y -= PITCH
    return y


def _cells(pdf: canvas.Canvas, columns: tuple[Column, ...], y: int, cells: dict[str, str]) -> None:
    for role, _label, x0, x1 in columns:
        text = cells.get(role)
        if not text:
            continue
        if role == "nature":
            pdf.drawString(x0 + 3, y, text)
        else:
            pdf.drawRightString(x1 - 3, y, text)
