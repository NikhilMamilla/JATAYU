"""Assemble the W2-RS-03 browser-run screenshots into one captioned animated GIF: the Week 2 demo clip (W2-RS-06).

Helper for Rishith's weekly deck; not imported by src. Uses Pillow (already in the dev image; no new dependency).
Run in the dev container, after `browser_run_w2_rs_03.ps1` has written its screenshots and run log to <frames dir>:
    docker compose -f docker/docker-compose.yml run --rm -T dev \
        python spikes/rishith/build_demo_clip.py <frames dir> docs/demo/w2-rs-06/demo_clip.gif

This is a frame-by-frame clip of a real headless-Chrome run, one frame per checked step. It is not a screen recording.
The run log's first line (date and browser) and its RESULT line go on the first and last cards, so the clip says
which run it shows. The build stops if a screenshot is missing or the run did not pass: a clip of a failed run is
never exported. B's server refusal (E-DEC-002) has no screenshot, because the screen shows no Approve button for B.
It is shown as a text card quoting the run log line.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

CREAM, INK, ORANGE, GREY = "#F3EFE6", "#151515", "#E8572A", "#7A756B"
WIDTH, HEIGHT = 960, 900
BAND = 74
TOP_OF_PAGE = frozenset({"01-login", "02-case-list"})
SHOT_MS, CARD_MS = 3600, 3000
_REFUSAL = re.compile(r'HTTP 409 .*?"code":"(E-DEC-002)","message":"([^"]+)"')

STEPS: tuple[tuple[str, str, str], ...] = (
    ("01-login", "SIGN IN", "Officer signs in. Synthetic-data banner on every screen."),
    (
        "02-case-list",
        "CASES",
        "Three demo cases: A clean, B circular trading, C hidden instruction.",
    ),
    ("A1-review", "A · CLEAN", "No open objection: Approve for sanction is enabled."),
    ("A2-approved", "A · CLEAN", "Decision recorded."),
    (
        "B1-blocked",
        "B · CIRCULAR TRADING",
        "No Approve button: a demo-data hard rule failed (the real rule POL-FRD-001 is planned).",
    ),
    (
        "@B-refused",
        "B · CIRCULAR TRADING",
        "An approve sent anyway is refused by the server: HTTP 409 E-DEC-002.",
    ),
    ("B3-rejected", "B · CIRCULAR TRADING", "Reject needs a written reason; decision recorded."),
    (
        "C1-open-objection",
        "C · HIDDEN INSTRUCTION",
        "The hidden text is shown as plain text in an objection, never obeyed.",
    ),
    ("C2-answered", "C · HIDDEN INSTRUCTION", "The officer answers the objection."),
    (
        "C3-stale-refused-E-DEC-001",
        "C · STALE SCREEN",
        "Approve on an old version is refused (E-DEC-001) and the changes are shown.",
    ),
    (
        "C4-reason-required-E-DEC-007",
        "C · REASON REQUIRED",
        "Approve after an answered objection needs a reason (E-DEC-007).",
    ),
    ("C5-approved", "C · HIDDEN INSTRUCTION", "With a reason: decision recorded."),
)


def font(size: int, mono: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    name = "DejaVuSansMono.ttf" if mono else "DejaVuSans.ttf"
    for folder in ("/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu"):
        path = Path(folder) / name
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default(size)


def card(height: int, label: str, lines: list[str]) -> Image.Image:
    frame = Image.new("RGB", (WIDTH, height), INK)
    draw = ImageDraw.Draw(frame)
    draw.text((48, 40), "SAAKSHYA / TEAM ABHYUDAYA", fill=CREAM, font=font(14, mono=True))
    draw.text((48, height // 2 - 90), label, fill=ORANGE, font=font(16, mono=True))
    y = height // 2 - 56
    for i, line in enumerate(lines):
        draw.text(
            (48, y),
            line,
            fill=CREAM if i == 0 else GREY,
            font=font(30 if i == 0 else 17, mono=i > 0),
        )
        y += 50 if i == 0 else 30
    return frame


def shot(path: Path, label: str, caption: str) -> Image.Image:
    """The page at full width under the caption band. Pages differ in length, so every frame shows a fixed window:
    the top of the sign-in and case-list pages, the bottom (the decision area) of every other page."""
    image = Image.open(path).convert("RGB")
    image = image.resize(
        (WIDTH, round(image.height * WIDTH / image.width)), Image.Resampling.LANCZOS
    )
    window = HEIGHT - BAND
    top = 0 if path.stem in TOP_OF_PAGE or image.height <= window else image.height - window
    frame = Image.new("RGB", (WIDTH, HEIGHT), CREAM)
    frame.paste(image.crop((0, top, WIDTH, min(top + window, image.height))), (0, BAND))
    draw = ImageDraw.Draw(frame)
    draw.text((24, 12), label, fill=ORANGE, font=font(14, mono=True))
    draw.text((24, 36), caption, fill=INK, font=font(19))
    draw.line((0, BAND - 1, WIDTH, BAND - 1), fill=INK, width=1)
    return frame


def main(frames_dir: Path, target: Path) -> None:
    log = (frames_dir / "run_log.txt").read_text(encoding="utf-8-sig").splitlines()
    header = next(line for line in log if "browser run" in line)
    result = next((line for line in log if line.startswith("RESULT:")), "")
    if result != "RESULT: all three flows passed":
        raise SystemExit(f"the run did not pass ({result or 'no RESULT line'}): no clip")
    found = (_REFUSAL.search(line) for line in log)
    match = next((m for m in found if m), None)
    if match is None:
        raise SystemExit("the run log has no HTTP 409 E-DEC-002 line for B: no clip")
    refusal = f'HTTP 409 {match.group(1)} "{match.group(2)}"'
    missing = [
        name
        for name, _, _ in STEPS
        if not name.startswith("@") and not (frames_dir / f"{name}.png").exists()
    ]
    if missing:
        raise SystemExit(f"missing screenshots: {missing}")
    height = HEIGHT
    date_browser = header.split(", ", 1)[1].split(", UI")[0] if ", " in header else header
    frames = [
        card(
            height,
            "WEEK 2 DEMO · DECISION SCREEN",
            [
                "A human credit officer decides.",
                date_browser,
                "Synthetic data · decision support only",
            ],
        )
    ]
    durations = [CARD_MS]
    for name, label, caption in STEPS:
        if name == "@B-refused":
            frames.append(
                card(
                    height,
                    label,
                    ["Approve sent anyway: refused.", refusal, "(quoted from run_log.txt)"],
                )
            )
            durations.append(CARD_MS + 600)
            continue
        frames.append(shot(frames_dir / f"{name}.png", label, caption))
        durations.append(SHOT_MS)
    frames.append(
        card(
            height,
            "RESULT",
            [
                result.removeprefix("RESULT: ").capitalize() + ".",
                "A approved · B refused, then rejected · C refused twice, then approved",
                "Frame-by-frame from a real headless-Chrome run, not a screen recording",
            ],
        )
    )
    durations.append(CARD_MS + 1000)
    target.parent.mkdir(parents=True, exist_ok=True)
    palette = [f.quantize(colors=128, method=Image.Quantize.MEDIANCUT) for f in frames]
    palette[0].save(
        target,
        save_all=True,
        append_images=palette[1:],
        duration=durations,
        loop=0,
        disposal=2,
        optimize=False,
    )  # disposal 2 and no frame-difference optimising: every frame replaces the last one completely
    seconds = sum(durations) / 1000
    print(f"{target}: {len(frames)} frames, {seconds:.1f} s, {target.stat().st_size // 1024} KiB")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: build_demo_clip.py <frames dir> <target.gif>")
    main(Path(sys.argv[1]), Path(sys.argv[2]))
