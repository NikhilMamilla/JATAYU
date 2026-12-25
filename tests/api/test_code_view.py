"""The "Idea and code" panel shows the code that runs, line for line."""

from __future__ import annotations

from pathlib import Path

from saakshya.api.code_view import IDEAS, code_view


def test_every_idea_points_at_the_real_lines_of_the_file() -> None:
    shown = [i for a in code_view().agents for i in a.ideas]
    assert len(shown) == len(IDEAS)
    for idea in shown:
        source = Path(idea.path).read_text(encoding="utf-8").split("\n")
        block = source[idea.first_line - 1 : idea.first_line - 1 + len(idea.lines)]
        assert [x.strip() for x in block] == [x.strip() for x in idea.lines], idea.idea_id
        assert idea.first_line <= idea.mark_from <= idea.mark_to < idea.first_line + len(idea.lines)


def test_every_step_has_an_idea() -> None:
    assert {a.agent for a in code_view().agents} == {
        "intake", "cash_flow", "fraud", "credit_risk", "policy", "structuring", "challenger", "cam_writer", "officer",
    }  # fmt: skip
