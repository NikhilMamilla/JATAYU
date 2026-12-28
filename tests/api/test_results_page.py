"""T-RES-01..10: GET /api/v1/engine/results, the "Test results" page. Rishith.

The file is written by the measurement (docs/results/benchmark_summary.json). These tests use fixtures of the same shape,
and one test reads the real file, so a change of its shape is found here and not on the stage.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from tests.api.helpers import Harness

import saakshya.api.results_view as results_module
from saakshya.api.results_view import BAD_FILE, NO_FILE, results_view, share_bp

pytestmark = pytest.mark.unit

URL = "/api/v1/engine/results"
REAL = Path("docs/results/benchmark_summary.json")

SUMMARY: dict[str, Any] = {
    "generated_on": "2026-12-25",
    "commit": "dfe750a",
    "sets": [
        {
            "id": "synthetic_lab_280",
            "title": "Made-up cases from our own generator",
            "made_by": "our generator",
            "cases": 280,
            "tricks": 240,
            "caught": 236,
            "honest": 40,
            "false_alarms": 0,
            "notes": ["The four misses were files not read within the time limit."],
        },
        {
            "id": "team_handmade",
            "title": "Cases a team member made by hand",
            "made_by": "a team member",
            "cases": 12,
            "tricks": 9,
            "caught": 6,
            "honest": 3,
            "false_alarms": 1,
            "notes": [],
        },
    ],
    "misses": [
        {"set": "synthetic_lab_280", "what": "Bank statement not read in 120 seconds", "count": 4},
        {
            "set": "team_handmade",
            "what": "A circle where a company keeps more than 20%",
            "count": 3,
        },
    ],
}


@pytest.fixture
def h() -> Harness:
    return Harness()


def _write(tmp_path: Path, content: object) -> Path:
    path = tmp_path / "benchmark_summary.json"
    path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
    return path


def test_t_res_01_each_set_on_its_own_with_precision_and_recall(
    h: Harness, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(results_module, "RESULTS", _write(tmp_path, SUMMARY))
    body = h.client.get(URL, headers=h.bearer(h.login("officer1"))).json()
    assert body["available"] is True and body["problem"] is None
    assert (body["generated_on"], body["commit"]) == ("2026-12-25", "dfe750a")
    lab, hand = body["sets"]  # two sets, never one sum
    assert (lab["cases"], lab["tricks"], lab["caught"], lab["missed"]) == (280, 240, 236, 4)
    assert (lab["honest"], lab["false_alarms"]) == (40, 0)
    assert lab["precision_bp"] == 10_000  # 236 / (236 + 0)
    assert lab["recall_bp"] == 9_833  # 236 / 240 = 98.333..%, rounded down
    assert hand["missed"] == 3
    assert hand["precision_bp"] == 8_571  # 6 / 7 = 85.714..%, rounded down
    assert hand["recall_bp"] == 6_666  # 6 / 9 = 66.666..%, rounded down, never up
    assert [(m["set_title"], m["count"]) for m in body["misses"]] == [
        ("Made-up cases from our own generator", 4),
        ("Cases a team member made by hand", 3),
    ]


def test_t_res_11_a_set_measured_on_another_day_keeps_its_own_day_and_commit(
    tmp_path: Path,
) -> None:
    """The 14 constructed cases ran days after the 280: one date for both would be wrong for one of them."""
    own = copy.deepcopy(SUMMARY)
    own["sets"][1].update(generated_on="2026-12-28", commit="6dc8318")
    lab, hand = results_view(_write(tmp_path, own)).sets
    assert (str(lab.generated_on), lab.commit) == ("2026-12-25", "dfe750a")  # the file's
    assert (str(hand.generated_on), hand.commit) == ("2026-12-28", "6dc8318")
    for half in (
        {"generated_on": "2026-12-28"},
        {"commit": "6dc8318"},
    ):  # a day without its commit, or the reverse
        broken = copy.deepcopy(SUMMARY)
        broken["sets"][1].update(half)
        assert results_view(_write(tmp_path, broken)).problem == BAD_FILE


def test_t_res_02_nothing_to_divide_gives_no_number() -> None:
    assert share_bp(0, 0) is None
    assert share_bp(0, 5) == 0
    assert share_bp(2, 3) == 6_666


def test_t_res_03_a_set_with_no_tricks_and_no_catches_has_no_precision_or_recall(
    tmp_path: Path,
) -> None:
    empty = copy.deepcopy(SUMMARY)
    empty["sets"] = [{**SUMMARY["sets"][0], "tricks": 0, "caught": 0, "cases": 40}]
    empty["misses"] = []
    (view,) = results_view(_write(tmp_path, empty)).sets
    assert view.precision_bp is None
    assert view.recall_bp is None


def test_t_res_04_a_missing_file_says_no_results_yet(tmp_path: Path) -> None:
    view = results_view(tmp_path / "not-there.json")
    assert view.available is False
    assert view.problem == NO_FILE
    assert view.sets == [] and view.misses == []


def _broken() -> list[object]:
    def changed(**set_changes: object) -> dict[str, Any]:
        out = copy.deepcopy(SUMMARY)
        out["sets"][0].update(set_changes)
        return out

    unknown_set = copy.deepcopy(SUMMARY)
    unknown_set["misses"][0]["set"] = "no_such_set"
    extra_key = copy.deepcopy(SUMMARY)
    extra_key["accuracy"] = "99%"
    twice = copy.deepcopy(SUMMARY)
    twice["sets"][1]["id"] = "synthetic_lab_280"
    no_sets = copy.deepcopy(SUMMARY)
    no_sets["sets"], no_sets["misses"] = [], []
    return [
        "{ not json",
        "[]",
        unknown_set,
        extra_key,
        twice,
        no_sets,
        changed(caught=241),  # more caught than tried
        changed(false_alarms=41),  # more false alarms than honest cases
        changed(cases=10),  # fewer cases than tricks and honest cases together
        changed(caught=-1),
        changed(caught="236"),  # a number written as text
        changed(caught=True),
        changed(caught=236.0),
        {**SUMMARY, "commit": "not a commit"},
        {**SUMMARY, "generated_on": "yesterday"},
    ]


@pytest.mark.parametrize("content", _broken())
def test_t_res_05_a_broken_file_says_no_results_yet(tmp_path: Path, content: object) -> None:
    view = results_view(_write(tmp_path, content))
    assert view.available is False
    assert view.problem == BAD_FILE
    assert view.sets == []


def test_t_res_06_a_huge_file_is_not_read(tmp_path: Path) -> None:
    padded = copy.deepcopy(SUMMARY)
    padded["sets"][0]["notes"] = ["x" * 300] * 20
    big = json.dumps(padded) + " " * (results_module.MAX_BYTES + 1)
    assert results_view(_write(tmp_path, big)).problem == BAD_FILE


@pytest.mark.parametrize("username", ["officer1", "analyst1", "admin1"])
def test_t_res_07_every_signed_in_role_may_read_it(
    h: Harness, username: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(results_module, "RESULTS", _write(tmp_path, SUMMARY))
    resp = h.client.get(URL, headers=h.bearer(h.login(username)))
    assert resp.status_code == 200
    assert resp.json()["available"] is True


def test_t_res_08_no_token_is_refused(h: Harness) -> None:
    resp = h.client.get(URL)
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "E-AUTH-004"


def test_t_res_09_the_api_says_no_results_yet_when_the_file_is_gone(
    h: Harness, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(results_module, "RESULTS", tmp_path / "gone.json")
    body = h.client.get(URL, headers=h.bearer(h.login("analyst1"))).json()
    assert body == {
        "available": False,
        "problem": NO_FILE,
        "generated_on": None,
        "commit": None,
        "sets": [],
        "misses": [],
    }


def test_t_res_10_the_real_file_has_the_right_shape() -> None:
    view = results_view(REAL)
    assert view.available is True, view.problem
    assert view.sets, "the measurement wrote no set"
    for s in view.sets:
        assert s.missed == s.tricks - s.caught >= 0
