"""In-memory ports for the ingestion service tests: they record every write, so replay, order and
"zero extra rows" are measured. Nothing here is a real store (Nikhil wires that, R-HK-01)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict
from typing import Any

from saakshya.contracts.documents import Document, DocumentProfile
from saakshya.contracts.evidence import Evidence
from saakshya.contracts.parsed import BankStatement
from saakshya.ingestion.child import tasks
from saakshya.ingestion.child.parent import ChildOutcome
from saakshya.ingestion.child.results import BankIngestReport
from saakshya.ingestion.service import StatementContext


class FakeStore:
    def __init__(self) -> None:
        self.evidence: dict[tuple[str, str], Evidence] = {}
        self.statements: dict[tuple[str, str, int], BankStatement] = {}
        self.profiles: dict[tuple[str, int], DocumentProfile] = {}
        self.done: dict[str, str] = {}
        self.signals: dict[tuple[str, str], Any] = {}
        self.parsed: dict[tuple[str, str], Any] = {}
        self.calls: list[str] = []
        self.changes = 0
        """Writes that inserted a new row or changed an existing one. A replay must add none."""

    def put(self, table: dict[Any, Any], key: Any, value: Any) -> None:
        if table.get(key) != value:
            self.changes += 1
        table[key] = value


class FakeWriter:
    def __init__(
        self, store: FakeStore, case_id: str, run_no: int, fail_on: str | None = None
    ) -> None:
        self.store, self.case_id, self.run_no, self.fail_on = store, case_id, run_no, fail_on

    def _enter(self, name: str) -> None:
        if self.fail_on == name:
            raise RuntimeError("store is down")
        self.store.calls.append(name)

    def write_evidence(self, items: tuple[Evidence, ...]) -> None:
        self._enter("write_evidence")
        for item in items:
            self.store.put(self.store.evidence, (self.case_id, item.ev_id), item)

    def write_bank_statement(self, stmt: BankStatement) -> None:
        self._enter("write_bank_statement")
        self.store.put(self.store.statements, (self.case_id, stmt.statement_id, self.run_no), stmt)

    def write_profile(self, profile: DocumentProfile) -> None:
        self._enter("write_profile")
        self.store.put(self.store.profiles, (profile.doc_id, self.run_no), profile)

    def mark_document_done(self, doc_id: str, status: str) -> None:
        self._enter("mark_document_done")
        self.store.put(self.store.done, doc_id, status)

    def write_parsed(self, doc: Any) -> None:
        self._enter("write_parsed")
        self.store.put(self.store.parsed, (type(doc).__name__, doc.model_dump_json()), doc)

    def write_scan_signals(self, signals: Any) -> None:
        self._enter("write_scan_signals")
        for signal in signals:
            self.store.put(self.store.signals, (self.case_id, signal.ev_id), signal)


class FakeReader:
    def __init__(self, documents: list[Document]) -> None:
        self._documents = tuple(documents)

    def documents(self) -> tuple[Document, ...]:
        return self._documents


class FakeOriginals:
    def __init__(self, files: dict[str, bytes]) -> None:
        self.files = files

    def put_original(self, case_id: str, data: bytes) -> str:  # pragma: no cover
        raise NotImplementedError

    def get_original(self, case_id: str, sha256: str) -> bytes:
        return self.files[sha256]


class FakeContexts:
    def __init__(self, by_doc: dict[str, StatementContext | None]) -> None:
        self.by_doc = by_doc

    def context_for(
        self, document: Document, account_masked: str | None
    ) -> StatementContext | None:
        return self.by_doc.get(document.doc_id)


def in_process_runner(
    task: str, data: bytes, *, limits: Any, result_model: Any, **_: Any
) -> ChildOutcome[Any]:
    """Runs the child task in this process: the same code, without the process, for fast tests."""
    function: Callable[[bytes, Any], bytes] = getattr(tasks, task.split(":")[1])
    raw = function(data, {"limits": asdict(limits)})
    return ChildOutcome(result=result_model.model_validate_json(raw), error_code=None, detail="ok")


def failing_runner(code: str) -> Callable[..., ChildOutcome[BankIngestReport]]:
    def run(*_a: Any, **_k: Any) -> ChildOutcome[BankIngestReport]:
        return ChildOutcome(result=None, error_code=code, detail="the parser stopped abnormally")

    return run
