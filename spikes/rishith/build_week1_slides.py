"""Render docs/weekly/slides/week1_slides.md to docs/weekly/slides/week1.pdf (one landscape page per "## " section).

Helper for Rishith's slides (not imported by src). Uses reportlab (pinned in the dev image). Run in the dev container:
    docker compose -f docker/docker-compose.yml run --rm -T dev python spikes/rishith/build_week1_slides.py
Standard PDF fonts; a bullet "[IMAGE: file]" puts that image (from the slides folder) in the right half. No personal data.
Fails if any slide's text runs below the footer, so an overfull slide is never exported silently.
"""

from __future__ import annotations

import re
import textwrap
from pathlib import Path

from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

SOURCE = Path("docs/weekly/slides/week1_slides.md")
TARGET = Path("docs/weekly/slides/week1.pdf")
WIDTH, HEIGHT = landscape(A4)
MARGIN = 48
FOOTER_Y = 24
IMAGE_CAPTION = "Headless Chrome 158, 3 Dec 2026: synthetic demo data"


def slides(text: str) -> list[tuple[str, list[str]]]:
    result: list[tuple[str, list[str]]] = []
    for block in re.split(r"^## ", text, flags=re.MULTILINE)[1:]:
        title, *lines = block.strip().splitlines()
        bullets = [line[2:].strip() for line in lines if line.startswith("- ")]
        result.append((title.strip(), bullets))
    return result


def render(deck: list[tuple[str, list[str]]]) -> None:
    pdf = canvas.Canvas(str(TARGET), pagesize=(WIDTH, HEIGHT))
    pdf.setTitle("Saakshya Week 1")
    pdf.setAuthor("Team Abhyudaya")
    total = len(deck)
    for number, (title, bullets) in enumerate(deck, start=1):
        pdf.setFillColorRGB(0.996, 0.953, 0.78)  # synthetic-data banner colour
        pdf.rect(0, HEIGHT - 26, WIDTH, 26, stroke=0, fill=1)
        pdf.setFillColorRGB(0.47, 0.21, 0.06)
        pdf.setFont("Helvetica-Bold", 10)
        pdf.drawCentredString(WIDTH / 2, HEIGHT - 17, "SYNTHETIC DATA - DECISION SUPPORT ONLY")
        pdf.setFillColorRGB(0.07, 0.09, 0.15)
        pdf.setFont("Helvetica-Bold", 24)
        y = HEIGHT - 80
        for line in textwrap.wrap(title, 60):
            pdf.drawString(MARGIN, y, line)
            y -= 30
        y -= 10
        images = [b[len("[IMAGE:") : -1].strip() for b in bullets if b.startswith("[IMAGE:")]
        bullets = [b for b in bullets if not b.startswith("[IMAGE:")]
        width_chars = 95
        if images:  # text in the left half, the image in the right half
            width_chars = 44  # stays left of the image at 15 pt (checked with stringWidth)
            image = ImageReader(str(SOURCE.parent / images[0]))
            px_w, px_h = image.getSize()
            img_w = WIDTH / 2 - MARGIN
            img_h = img_w * px_h / px_w  # keep the screenshot's own aspect ratio
            img_y = y - img_h + 10
            pdf.drawImage(image, WIDTH / 2, img_y, img_w, img_h)
            pdf.setStrokeColorRGB(0.82, 0.84, 0.86)
            pdf.rect(WIDTH / 2, img_y, img_w, img_h, stroke=1, fill=0)
            pdf.setFont("Helvetica", 9)
            pdf.drawString(WIDTH / 2, img_y - 14, IMAGE_CAPTION)
        pdf.setFont("Helvetica", 15)
        for bullet in bullets:
            wrapped = textwrap.wrap(bullet, width_chars) or [""]
            pdf.drawString(MARGIN, y, "•")
            for i, line in enumerate(wrapped):
                pdf.drawString(MARGIN + 18, y, line)
                y -= 21 if i < len(wrapped) - 1 else 27
        if (
            y + 27 < FOOTER_Y + 16
        ):  # y + 27 is the last baseline drawn; it must stay above the footer
            raise SystemExit(f"slide {number} ({title!r}) is too long: shorten its bullets")
        pdf.setFont("Helvetica", 9)
        pdf.setFillColorRGB(0.29, 0.33, 0.39)
        pdf.drawString(MARGIN, FOOTER_Y, "Saakshya - Team Abhyudaya - Week 1 (1-7 Dec 2026)")
        pdf.drawRightString(WIDTH - MARGIN, FOOTER_Y, f"{number} / {total}")
        pdf.showPage()
    pdf.save()


if __name__ == "__main__":
    deck = slides(SOURCE.read_text(encoding="utf-8"))
    render(deck)
    print(f"{len(deck)} slides -> {TARGET} ({TARGET.stat().st_size} bytes)")
