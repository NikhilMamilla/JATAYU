"""The approval safety script: it passes on the real code, and fails as soon as a control is taken away."""

from __future__ import annotations

import pytest
from spikes.nikhil import approval_safety

from saakshya.store import decisions

pytestmark = pytest.mark.unit


def _lines(capsys: pytest.CaptureFixture[str]) -> dict[str, str]:
    """`{name of the check: OK or WRONG}`"""
    lines = [line for line in capsys.readouterr().out.splitlines() if ":" in line]
    return {line.split(maxsplit=1)[1].split(":")[0]: line.split()[0] for line in lines}


def test_every_check_is_ok_on_the_real_code(capsys: pytest.CaptureFixture[str]) -> None:
    assert approval_safety.main() == 0
    assert _lines(capsys) == dict.fromkeys(
        (
            "Clean case",
            "Disabled officer",
            "Missing rule",
            "Edited amount",
            "Edited memo",
            "Stale version",
            "Open critical objection",
            "Double click",
        ),
        "OK",
    )


@pytest.mark.parametrize(
    ("control", "wrong"),
    [
        ("_was_edited", {"Edited amount", "Edited memo"}),
        ("objection_blocks_approval", {"Open critical objection"}),
    ],
)
def test_it_ends_with_an_error_when_a_control_is_gone(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    control: str,
    wrong: set[str],
) -> None:
    monkeypatch.setattr(decisions, control, lambda *_: False)
    assert approval_safety.main() == 1
    assert {name for name, result in _lines(capsys).items() if result == "WRONG"} == wrong


def test_a_crash_is_wrong_too(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: object, **__: object) -> None:
        raise RuntimeError("broken")

    monkeypatch.setattr(approval_safety.lifecycle, "submit_decision", broken)
    assert approval_safety.main() == 1
    assert set(_lines(capsys).values()) == {"WRONG"}
