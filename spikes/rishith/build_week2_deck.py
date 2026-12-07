"""Render docs/team/week2_deck.md to docs/team/week2_deck.pdf in the editorial deck style (MASTER_PROMPT 13.3).

Helper for Rishith's weekly deck (W2-RS-06); not imported by src. Uses reportlab (pinned in the dev image). Run in the
dev container:
    docker compose -f docker/docker-compose.yml run --rm -T dev python spikes/rishith/build_week2_deck.py

Style: cream F3EFE6, ink 151515, orange E8572A, grey 7A756B; Courier for small uppercase labels and page marks,
Helvetica for headings and text; thin rules; "SAAKSHYA / TEAM ABHYUDAYA" header; a sources line at the bottom; a dark
cover; each slide's speaker notes go into the PDF as a text annotation that starts with the speaker's name.

Source format, one slide per "## " section:
    ## 03 — WHAT WORKS | Heading text  (the number matches the page mark; the cover is 01)
    Speaker: Name
    Sources: where the facts come from
    Notes: what the speaker says (one line)
    Image: path/from/repo/root.png | caption
    - WORKING: a claim
Every bullet on a content slide must start with WORKING, STUB, PLANNED, RISK or ASK (the row asks that every claim is
marked). The build stops with an error on an untagged bullet, a missing speaker or sources line, or text that would
run into the footer, so a bad slide is never exported silently.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

SOURCE = Path("docs/team/week2_deck.md")
TARGET = Path("docs/team/week2_deck.pdf")
WIDTH, HEIGHT = landscape(A4)
MARGIN = 48
FOOTER_RULE_Y = 44
LOWEST_TEXT_Y = 58

CREAM = HexColor("#F3EFE6")
INK = HexColor("#151515")
ORANGE = HexColor("#E8572A")
GREY = HexColor("#7A756B")

TAGS = ("WORKING", "STUB", "PLANNED", "RISK", "ASK")
TAG_BOX_W = 64
TEXT_FONT, TEXT_SIZE, TEXT_LEAD = "Helvetica", 15, 19


@dataclass
class Slide:
    label: str
    heading: str
    speaker: str = ""
    sources: str = ""
    notes: str = ""
    image: str = ""
    caption: str = ""
    bullets: list[tuple[str, str]] = field(default_factory=list)

    @property
    def is_cover(self) -> bool:
        return self.label.upper().startswith("COVER")


def parse(text: str) -> list[Slide]:
    deck: list[Slide] = []
    for block in re.split(r"^## ", text, flags=re.MULTILINE)[1:]:
        head, *lines = block.strip().splitlines()
        label, _, heading = head.partition("|")
        slide = Slide(label=label.strip(), heading=heading.strip())
        for raw in lines:
            line = raw.strip()
            key, _, value = line.partition(":")
            if key in ("Speaker", "Sources", "Notes"):
                setattr(slide, key.lower(), value.strip())
            elif key == "Image":
                path, _, caption = value.partition("|")
                slide.image, slide.caption = path.strip(), caption.strip()
            elif line.startswith("- "):
                tag, sep, rest = line[2:].partition(":")
                if sep and tag.strip() in TAGS:
                    slide.bullets.append((tag.strip(), rest.strip()))
                elif slide.is_cover:
                    slide.bullets.append(("", line[2:].strip()))
                else:
                    raise SystemExit(f"slide '{slide.label}': untagged bullet: {line[:60]}")
        if not slide.speaker or not slide.sources:
            raise SystemExit(f"slide '{slide.label}': needs a Speaker and a Sources line")
        deck.append(slide)
    return deck


def wrap(text: str, font: str, size: float, width: float) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in text.split():
        trial = f"{current} {word}".strip()
        if stringWidth(trial, font, size) <= width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def chrome(pdf: canvas.Canvas, slide: Slide, number: int, total: int) -> None:
    """Background, header, rules, sources line and page mark (shared by every content slide)."""
    pdf.setFillColor(CREAM)
    pdf.rect(0, 0, WIDTH, HEIGHT, stroke=0, fill=1)
    pdf.setFillColor(INK)
    pdf.setFont("Courier-Bold", 8.5)
    pdf.drawString(MARGIN, HEIGHT - 32, "SAAKSHYA / TEAM ABHYUDAYA")
    pdf.setFillColor(GREY)
    pdf.setFont("Courier", 8.5)
    pdf.drawCentredString(WIDTH / 2, HEIGHT - 32, "SYNTHETIC DATA · DECISION SUPPORT ONLY")
    pdf.drawRightString(WIDTH - MARGIN, HEIGHT - 32, "WEEK 2 · 7–11 DEC 2026")
    pdf.setStrokeColor(INK)
    pdf.setLineWidth(0.5)
    pdf.line(MARGIN, HEIGHT - 40, WIDTH - MARGIN, HEIGHT - 40)
    pdf.line(MARGIN, FOOTER_RULE_Y, WIDTH - MARGIN, FOOTER_RULE_Y)
    mark = f"{slide.speaker.upper()} · {number:02d} / {total:02d}"
    pdf.setFont("Courier", 7.5)
    pdf.setFillColor(GREY)
    sources = f"SOURCES: {slide.sources}"
    room = WIDTH - 2 * MARGIN - stringWidth(mark, "Courier", 8) - 24
    if stringWidth(sources, "Courier", 7.5) > room:
        raise SystemExit(f"slide '{slide.label}': sources line too long for one line")
    pdf.drawString(MARGIN, FOOTER_RULE_Y - 14, sources)
    pdf.setFont("Courier-Bold", 8)
    pdf.setFillColor(INK)
    pdf.drawRightString(WIDTH - MARGIN, FOOTER_RULE_Y - 14, mark)


def tag_box(pdf: canvas.Canvas, tag: str, x: float, top: float) -> None:
    filled = {"WORKING": INK, "STUB": ORANGE}
    y = top - 12
    pdf.setLineWidth(0.6)
    if tag in filled:
        pdf.setFillColor(filled[tag])
        pdf.rect(x, y, TAG_BOX_W - 8, 13, stroke=0, fill=1)
        pdf.setFillColor(CREAM)
    else:
        colour = GREY if tag == "PLANNED" else ORANGE if tag == "RISK" else INK
        pdf.setStrokeColor(colour)
        pdf.rect(x, y, TAG_BOX_W - 8, 13, stroke=1, fill=0)
        pdf.setFillColor(colour)
    pdf.setFont("Courier-Bold", 8)
    pdf.drawCentredString(x + (TAG_BOX_W - 8) / 2, y + 3.5, tag)


def content(pdf: canvas.Canvas, slide: Slide) -> None:
    pdf.setFillColor(ORANGE)
    pdf.setFont("Courier-Bold", 10)
    pdf.drawString(MARGIN, HEIGHT - 72, slide.label.upper())
    text_right = WIDTH / 2 - 8 if slide.image else WIDTH - MARGIN
    pdf.setFillColor(INK)
    pdf.setFont("Helvetica-Bold", 25)
    y = HEIGHT - 104
    for line in wrap(slide.heading, "Helvetica-Bold", 25, WIDTH - 2 * MARGIN):
        pdf.drawString(MARGIN, y, line)
        y -= 30
    top = y - 4
    if slide.image:
        image_box(pdf, slide, top)
    y = top
    lowest = top
    for tag, text in slide.bullets:
        tag_box(pdf, tag, MARGIN, y - 1)
        pdf.setFillColor(INK)
        pdf.setFont(TEXT_FONT, TEXT_SIZE)
        for line in wrap(text, TEXT_FONT, TEXT_SIZE, text_right - MARGIN - TAG_BOX_W):
            lowest = y - 10
            pdf.drawString(MARGIN + TAG_BOX_W, lowest, line)
            y -= TEXT_LEAD
        y -= 11
    if lowest < LOWEST_TEXT_Y:
        raise SystemExit(f"slide '{slide.label}': text runs into the footer; cut a line")


def image_box(pdf: canvas.Canvas, slide: Slide, top: float) -> None:
    image = ImageReader(slide.image)
    px_w, px_h = image.getSize()
    box_x, box_w, box_h = WIDTH / 2 + 8, WIDTH / 2 - 8 - MARGIN, top - LOWEST_TEXT_Y - 14
    scale = min(box_w / px_w, box_h / px_h)
    w, h = px_w * scale, px_h * scale
    pdf.drawImage(image, box_x, top - h, w, h)
    pdf.setStrokeColor(INK)
    pdf.setLineWidth(0.5)
    pdf.rect(box_x, top - h, w, h, stroke=1, fill=0)
    pdf.setFillColor(GREY)
    pdf.setFont("Courier", 7)
    pdf.drawString(box_x, top - h - 10, slide.caption.upper())


def cover(pdf: canvas.Canvas, slide: Slide, total: int) -> None:
    pdf.setFillColor(INK)
    pdf.rect(0, 0, WIDTH, HEIGHT, stroke=0, fill=1)
    pdf.setFillColor(CREAM)
    pdf.setFont("Courier-Bold", 8.5)
    pdf.drawString(MARGIN, HEIGHT - 32, "SAAKSHYA / TEAM ABHYUDAYA")
    pdf.setFillColor(ORANGE)
    pdf.setFont("Courier-Bold", 10)
    pdf.drawString(
        MARGIN,
        HEIGHT - 190,
        slide.label.upper().removeprefix("COVER").strip(" —-|") or "WEEKLY REVIEW",
    )
    pdf.setFillColor(CREAM)
    pdf.setFont("Helvetica-Bold", 40)
    y = HEIGHT - 240
    for line in wrap(slide.heading, "Helvetica-Bold", 40, WIDTH - 2 * MARGIN):
        pdf.drawString(MARGIN, y, line)
        y -= 46
    pdf.setStrokeColor(ORANGE)
    pdf.setLineWidth(1.2)
    pdf.line(MARGIN, y + 20, MARGIN + 120, y + 20)
    pdf.setFont("Courier", 9)
    y -= 6
    for _, text in slide.bullets:
        pdf.drawString(MARGIN, y, text.upper())
        y -= 15
    pdf.setFillColor(GREY)
    pdf.setFont("Courier", 7.5)
    pdf.drawString(MARGIN, FOOTER_RULE_Y - 14, f"SOURCES: {slide.sources}")
    pdf.drawRightString(
        WIDTH - MARGIN, FOOTER_RULE_Y - 14, f"{slide.speaker.upper()} · 01 / {total:02d}"
    )


def render(deck: list[Slide]) -> None:
    pdf = canvas.Canvas(str(TARGET), pagesize=(WIDTH, HEIGHT))
    pdf.setTitle("Saakshya Week 2")
    pdf.setAuthor("Team Abhyudaya")
    total = len(deck)
    for number, slide in enumerate(deck, start=1):
        if slide.is_cover:
            cover(pdf, slide, total)
        else:
            chrome(pdf, slide, number, total)
            content(pdf, slide)
        if slide.notes:
            notes = f"Speaker: {slide.speaker}. {slide.notes}"
            pdf.textAnnotation(notes, Rect=(WIDTH - 30, 8, WIDTH - 14, 24), relative=0)
        pdf.showPage()
    pdf.save()


def main() -> None:
    deck = parse(SOURCE.read_text(encoding="utf-8"))
    render(deck)
    print(f"{TARGET}: {len(deck)} slides")


if __name__ == "__main__":
    main()
