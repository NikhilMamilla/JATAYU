"""N6: the worker's heartbeat comes from `worker.heartbeat_s` of `config/app.yaml`. A value it cannot use, or one
that is not smaller than the abandoned-after time in use, refuses the start before the store is opened."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
import yaml
from synthetic.scenarios import build_scenario_a
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.orchestrator import main, worker
from saakshya.store import lifecycle

pytestmark = pytest.mark.unit

APP_CONFIG = Path(__file__).resolve().parents[2] / "config" / "app.yaml"


def _settings(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "app.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_the_worker_receives_the_configured_heartbeat(
    conn: sqlite3.Connection, clock: FakeClock, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case_id = seed_case_from_bundle(conn, clock, build_scenario_a(1)[0])
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    real, received = worker.run_one_job, []

    def record(*args: object, **kwargs: object) -> bool:
        received.append(kwargs.get("heartbeat_interval_s"))
        return real(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(worker, "run_one_job", record)
    startup = main.prepare(app_config=_settings(tmp_path, "worker:\n  heartbeat_s: 7\n"))
    assert main.serve(conn, clock, startup, until_idle=True) == 1
    assert received == [7, 7]  # the job, then the empty queue


def test_the_shipped_setting_is_the_one_in_use() -> None:
    shipped = yaml.safe_load(APP_CONFIG.read_text(encoding="utf-8"))["worker"]
    assert main.prepare().heartbeat_s == shipped["heartbeat_s"]
    assert shipped["heartbeat_s"] < shipped["abandoned_after_s"] == main.ABANDONED_AFTER_S


@pytest.mark.parametrize(
    "text",
    [
        "worker: {}",
        "worker: 10",
        "other: 1",
        "",
        "worker: [unclosed",
        "worker: {heartbeat_s: 0}",
        "worker: {heartbeat_s: -5}",
        "worker: {heartbeat_s: 2.5}",
        "worker: {heartbeat_s: true}",
        "worker: {heartbeat_s: ten}",
    ],
)
def test_a_missing_or_unusable_heartbeat_refuses_to_start(tmp_path: Path, text: str) -> None:
    with pytest.raises(main.StartupRefused) as refused:
        main.prepare(app_config=_settings(tmp_path, text))
    assert refused.value.code == main.SETTINGS_INVALID


def test_a_missing_settings_file_refuses_to_start(tmp_path: Path) -> None:
    with pytest.raises(main.StartupRefused) as refused:
        main.prepare(app_config=tmp_path / "absent.yaml")
    assert refused.value.code == main.SETTINGS_INVALID


@pytest.mark.parametrize("heartbeat_s", [60, 61])
def test_a_heartbeat_not_smaller_than_the_abandoned_after_time_refuses_to_start(
    tmp_path: Path, heartbeat_s: int
) -> None:
    path = _settings(tmp_path, f"worker: {{heartbeat_s: {heartbeat_s}}}")
    with pytest.raises(main.StartupRefused) as refused:
        main.prepare(app_config=path, abandoned_after_s=60)
    assert refused.value.code == main.HEARTBEAT_TOO_LONG
    assert main.prepare(app_config=path, abandoned_after_s=62).heartbeat_s == heartbeat_s


def test_the_process_compares_with_the_abandoned_after_time_in_use_and_opens_no_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The shipped heartbeat is fine for 60 s but not for the 10 s this worker is told to use."""
    database = tmp_path / "never.db"
    monkeypatch.setenv("SAAKSHYA_DB_PATH", str(database))
    monkeypatch.setenv("SAAKSHYA_ABANDONED_AFTER_S", "10")
    monkeypatch.delenv("SAAKSHYA_APP_CONFIG_PATH", raising=False)
    monkeypatch.setattr(main, "serve", lambda *a, **k: pytest.fail("the worker started"))
    assert main.main() == main.EXIT_REFUSED
    lines = capsys.readouterr().err.strip().splitlines()
    assert len(lines) == 1 and lines[0].startswith("HEARTBEAT_TOO_LONG")
    assert not database.exists()
