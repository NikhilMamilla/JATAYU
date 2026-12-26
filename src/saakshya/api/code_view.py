"""The code behind each step, for the "Idea and code" panel. A read only; it holds no case data.

The text is taken from the modules that are LOADED in this server (`inspect`), not from a copy in a document, so the
screen can't show other code than the code that runs. Only the functions named in
`code_ideas.py` can be asked for.
"""

from __future__ import annotations

import hashlib
import importlib
import inspect
import textwrap
from functools import lru_cache
from operator import attrgetter
from pathlib import Path

from saakshya.api.code_ideas import IDEAS
from saakshya.api.schemas import ApiModel


class CodeNoteView(ApiModel):
    text: str
    from_line: int
    to_line: int


class CodeIdeaView(ApiModel):
    idea_id: str
    title: str
    plain: str
    path: str
    function: str
    first_line: int
    lines: list[str]
    mark_from: int
    mark_to: int
    sha256: str
    notes: list[CodeNoteView]
    goes_in: str
    comes_out: str
    why: str


class CodeAgentView(ApiModel):
    agent: str
    ideas: list[CodeIdeaView]


class CodeView(ApiModel):
    agents: list[CodeAgentView]


def _lines(text: str, start: str, end: str, at: int) -> tuple[int, int, int]:
    """(first line, last line, where the search ended) of a part, counted from 0. A text that is not
    there raises ValueError: a test loads every idea."""
    found = text.index(start, at)
    first = text.count("\n", 0, found)
    if not end:
        return first, first, found
    stop = text.index(end, found)
    return first, text.count("\n", 0, stop), found


@lru_cache(maxsize=1)
def code_view() -> CodeView:
    agents: dict[str, list[CodeIdeaView]] = {}
    root = Path(inspect.getfile(importlib.import_module("saakshya"))).parent.parent
    for idea in IDEAS:
        module_name, _, name = idea.function.partition(":")
        module = importlib.import_module(f"saakshya.{module_name}")
        source, first = inspect.getsourcelines(attrgetter(name)(module))
        text = "".join(source)
        begin, stop, at = _lines(text, idea.start, idea.end, 0)
        notes = []
        for note in idea.notes:
            low, high, _ = _lines(text, note.start, note.end, text.rfind("\n", 0, at) + 1)
            notes.append(CodeNoteView(text=note.text, from_line=first + low, to_line=first + high))
        agents.setdefault(idea.agent, []).append(
            CodeIdeaView(
                idea_id=idea.idea_id,
                title=idea.title,
                plain=idea.plain,
                path=str(Path(inspect.getfile(module)).relative_to(root.parent)),
                function=name,
                first_line=first,
                lines=textwrap.dedent(text).rstrip("\n").split("\n"),
                mark_from=first + begin,
                mark_to=first + stop,
                sha256=hashlib.sha256(text.encode()).hexdigest(),
                notes=notes,
                goes_in=idea.goes_in,
                comes_out=idea.comes_out,
                why=idea.why,
            )
        )
    return CodeView(agents=[CodeAgentView(agent=a, ideas=i) for a, i in agents.items()])
