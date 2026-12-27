"""A crash must not write the data of a case to the log."""

from __future__ import annotations

import pytest
import structlog
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel
from tests.store.conftest import FakeClock

from saakshya.api.app import create_app
from saakshya.orchestrator import main
from saakshya.store import db
from saakshya.store.crash import crash

pytestmark = pytest.mark.unit
PRIVATE = "SYNTHETIC-HOLDER-4471"


class _Paper(BaseModel):
    pages: int


def _breaks(*_: object, **__: object) -> None:
    holder = PRIVATE
    _Paper.model_validate({"pages": holder})  # the message of this error repeats the value


def test_the_type_and_the_place_are_there_and_the_data_is_not() -> None:
    try:
        _breaks()
    except ValueError as exc:
        fields = crash(exc)
    assert fields["error_type"] == "ValidationError"
    assert "test_crash_log.py:" in fields["where"] and "_breaks" in fields["where"]
    assert PRIVATE not in str(fields)


def test_a_crash_of_a_job_writes_no_data(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    stop = main.StopFlag()

    def once(*_: object, **__: object) -> None:
        stop.set()
        _breaks()

    monkeypatch.setattr(main.worker, "run_one_job", once)
    main.serve(db.connect_and_migrate(":memory:"), FakeClock(), main.prepare(), stop=stop)
    written = "".join(capsys.readouterr())
    assert "worker.job_raised" in written and "ValidationError" in written
    assert PRIVATE not in written


def test_a_crash_of_the_api_writes_no_data(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("SAAKSHYA_ENV", "dev")
    app: FastAPI = create_app()
    app.add_api_route("/api/v1/_test/crash", _crash)
    answer = TestClient(app, raise_server_exceptions=False).get("/api/v1/_test/crash")
    written = "".join(capsys.readouterr())
    assert answer.status_code == 500
    assert "unhandled_error" in written and "ValidationError" in written
    assert PRIVATE not in written + answer.text


def _crash() -> None:
    _breaks()


def test_nobody_logs_a_whole_exception() -> None:
    """`log.exception` and `exc_info` bring the message and the local variables back."""
    from pathlib import Path

    assert structlog.is_configured() is False  # so the default, talkative renderer is in use
    for file in Path("src/saakshya").rglob("*.py"):
        text = file.read_text(encoding="utf-8")
        assert "log.exception(" not in text and "exc_info" not in text, file
