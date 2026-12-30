"""The "Idea and code" panel shows the code that runs, line for line, and each note stands beside the lines it speaks of."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from saakshya.api.code_ideas import IDEAS, Idea
from saakshya.api.code_view import CodeIdeaView, code_view

pytestmark = pytest.mark.unit
SHOWN = {(a.agent, i.idea_id): i for a in code_view().agents for i in a.ideas}


def _text(shown: CodeIdeaView, first: int, last: int) -> str:
    return "\n".join(shown.lines[first - shown.first_line : last - shown.first_line + 1])


def test_every_step_and_the_system_have_six_to_eight_pieces() -> None:
    count = Counter(i.agent for i in IDEAS)
    assert set(count) == {
        "intake", "cash_flow", "fraud", "credit_risk", "policy", "structuring", "challenger", "cam_writer", "officer", "system",
    }  # fmt: skip
    assert all(6 <= n <= 8 for n in count.values()), count
    assert len({i.idea_id for i in IDEAS}) == len({i.title for i in IDEAS}) == len(IDEAS)


@pytest.mark.parametrize("idea", IDEAS, ids=lambda i: i.idea_id)
def test_a_piece_points_at_the_real_lines_of_the_file(idea: Idea) -> None:
    shown = SHOWN[idea.agent, idea.idea_id]
    source = Path(shown.path).read_text(encoding="utf-8").split("\n")
    block = source[shown.first_line - 1 : shown.first_line - 1 + len(shown.lines)]
    assert [x.strip() for x in block] == [x.strip() for x in shown.lines]
    size = shown.mark_to - shown.mark_from + 1
    assert size <= 25 and (size >= 5 or size >= len(shown.lines) - 4), size


@pytest.mark.parametrize("idea", IDEAS, ids=lambda i: i.idea_id)
def test_each_note_stands_beside_the_lines_it_speaks_of(idea: Idea) -> None:
    shown = SHOWN[idea.agent, idea.idea_id]
    assert 3 <= len(shown.notes) <= 6
    for wanted, note in zip(idea.notes, shown.notes, strict=True):
        assert shown.mark_from <= note.from_line <= note.to_line <= shown.mark_to, wanted
        text = _text(shown, note.from_line, note.to_line)
        assert wanted.start in text and wanted.end in text
    assert len({(n.from_line, n.to_line) for n in shown.notes}) == len(shown.notes)
