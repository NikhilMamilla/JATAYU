"""Conformance tests for the ports.py Protocols: a minimal fake must satisfy the shape."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime

import pytest

from saakshya.contracts.agent_io import AgentContext, AgentInput, AgentOutput, Budget, LLMResult
from saakshya.contracts.enums import AgentStatus
from saakshya.contracts.evidence import Evidence
from saakshya.contracts.findings import Finding
from saakshya.contracts.formulas import BpsToRatioReq, FormulaRequest, FormulaResult
from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.llm import LLMRequest
from saakshya.contracts.metrics import Metric
from saakshya.contracts.objections import Objection
from saakshya.contracts.policy import PolicyBundle, PolicyResult
from saakshya.contracts.ports import (
    AgentFn,
    AgentWriter,
    CaseReader,
    Clock,
    EvidenceResolver,
    IngestionIssue,
    IngestionPort,
    IngestionReport,
    IngestionWriter,
    LLMCachePort,
    LLMCallLogPort,
    LLMPort,
    OriginalFileStore,
    ScanSignal,
    UploadChunkAck,
    UploadSession,
)

pytestmark = pytest.mark.unit

_SHA = "d" * 64
_EV_ID = make_ev_id(_SHA, "T", 0, 0)
_CASE_ID = "11111111-1111-1111-1111-111111111111"


class _FakeClock:
    def now(self) -> datetime:
        return datetime(2026, 12, 1, tzinfo=UTC)


class _FakeResolver:
    def __init__(self) -> None:
        self._evidence = Evidence(
            ev_id=_EV_ID,
            case_id=_CASE_ID,
            doc_id="22222222-2222-2222-2222-222222222222",
            page=0,
            row=0,
            kind="T",
            extraction_source="pdf_text",
            text_excerpt="x",
            created_run_no=1,
        )

    def exists(self, ev_id: str, case_id: str) -> bool:
        return ev_id == self._evidence.ev_id and case_id == self._evidence.case_id

    def get(self, ev_id: str, case_id: str) -> Evidence:
        if not self.exists(ev_id, case_id):
            raise KeyError(ev_id)
        return self._evidence


def test_fake_clock_satisfies_clock_protocol() -> None:
    clock: Clock = _FakeClock()
    assert clock.now().year == 2026


def test_fake_resolver_satisfies_evidence_resolver_protocol() -> None:
    resolver: EvidenceResolver = _FakeResolver()
    assert resolver.exists(_EV_ID, _CASE_ID) is True
    assert resolver.get(_EV_ID, _CASE_ID).ev_id == _EV_ID
    assert resolver.exists("ev:FFFFFF:T:p000:r000", _CASE_ID) is False


class _EmptyCaseReader:
    """The minimal fake: every read returns nothing for this case."""

    def documents(self) -> tuple[object, ...]:
        return ()

    def transactions(self) -> tuple[object, ...]:
        return ()

    def bank_statements(self) -> tuple[object, ...]:
        return ()

    def gst_returns(self) -> tuple[object, ...]:
        return ()

    def itr_returns(self) -> tuple[object, ...]:
        return ()

    def financial_statements(self) -> tuple[object, ...]:
        return ()

    def kyc_packs(self) -> tuple[object, ...]:
        return ()

    def udyam_records(self) -> tuple[object, ...]:
        return ()

    def bureau_reports(self) -> tuple[object, ...]:
        return ()

    def loan_applications(self) -> tuple[object, ...]:
        return ()

    def metrics(self) -> tuple[Metric, ...]:
        return ()

    def findings(self) -> tuple[Finding, ...]:
        return ()

    def objections(self) -> tuple[Objection, ...]:
        return ()

    def get_risk_assessment(self, case_id: object, run_no: int) -> object:
        return None

    def scan_signals(self) -> tuple[object, ...]:
        return ()

    def policy_results(self) -> tuple[object, ...]:
        return ()

    def proposals(self) -> tuple[object, ...]:
        return ()

    def cam_versions(self) -> tuple[object, ...]:
        return ()


class _RecordingWriter:
    def __init__(self) -> None:
        self.written: list[object] = []

    def write_finding(self, finding: Finding) -> None:
        self.written.append(finding)

    def write_metric(self, metric: Metric) -> None:
        self.written.append(metric)

    def write_objection(self, objection: Objection) -> None:
        self.written.append(objection)

    def write_message(self, message: object) -> None:
        self.written.append(message)

    def write_risk_assessment(self, risk_assessment: object) -> None:
        self.written.append(risk_assessment)

    def write_policy_results(self, results: tuple[object, ...]) -> None:
        self.written.append(results)

    def write_proposal(self, proposal: object) -> None:
        self.written.append(proposal)

    def write_cam_version(self, cam_version: object) -> None:
        self.written.append(cam_version)


class _FakeFormulaPort:
    def calc(self, request: FormulaRequest) -> FormulaResult:
        return FormulaResult(
            formula_id=request.formula_id,
            formula_version=1,
            status="OK",
            value_text="1.0",
            unit="RATIO",
        )


class _FakePolicyEnginePort:
    def evaluate(
        self,
        bundle: PolicyBundle,
        facts: Mapping[str, object],
        ev_ids: Mapping[str, tuple[str, ...]],
        stage: str | None,
    ) -> tuple[PolicyResult, ...]:
        return ()


class _FakeLLMPort:
    def generate_text(self, req: LLMRequest) -> LLMResult:
        raise NotImplementedError

    def generate_structured(self, req: LLMRequest) -> LLMResult:
        raise NotImplementedError


def test_fake_llm_port_satisfies_protocol() -> None:
    llm: LLMPort = _FakeLLMPort()
    assert llm is not None


class _FakeLLMCachePort:
    def __init__(self) -> None:
        self._store: dict[str, object] = {}

    def get(self, key: str) -> object | None:
        return self._store.get(key)

    def put(self, key: str, response: object) -> None:
        self._store[key] = response


def test_fake_llm_cache_port_satisfies_protocol() -> None:
    cache: LLMCachePort = _FakeLLMCachePort()
    assert cache.get("a" * 64) is None
    cache.put("a" * 64, object())
    assert cache.get("a" * 64) is not None


class _FakeLLMCallLogPort:
    def __init__(self) -> None:
        self.recorded: list[object] = []

    def record(self, call: object) -> None:
        self.recorded.append(call)


def test_fake_llm_call_log_port_satisfies_protocol() -> None:
    log: LLMCallLogPort = _FakeLLMCallLogPort()
    log.record(object())
    assert len(log.recorded) == 1


def test_fake_case_reader_satisfies_protocol() -> None:
    reader: CaseReader = _EmptyCaseReader()
    assert reader.metrics() == ()
    assert reader.findings() == ()
    assert reader.objections() == ()
    assert reader.transactions() == ()


def test_fake_writer_satisfies_protocol() -> None:
    writer: AgentWriter = _RecordingWriter()
    assert writer.written == []


def test_agent_context_aggregates_every_port() -> None:
    ctx = AgentContext(
        case=_EmptyCaseReader(),
        out=_RecordingWriter(),
        clock=_FakeClock(),
        budget=Budget(max_tokens=100, max_llm_calls=1, max_wall_s=30),
        llm=None,
        resolver=_FakeResolver(),
        formulas=_FakeFormulaPort(),
        policy=_FakePolicyEnginePort(),
    )
    assert ctx.llm is None
    assert ctx.case.metrics() == ()
    assert ctx.formulas.calc(BpsToRatioReq(bps=100)).formula_id == "BPS_TO_RATIO"


def test_agent_context_defaults_ingest_to_none() -> None:
    ctx = AgentContext(
        case=_EmptyCaseReader(),
        out=_RecordingWriter(),
        clock=_FakeClock(),
        budget=Budget(max_tokens=100, max_llm_calls=1, max_wall_s=30),
        llm=None,
        resolver=_FakeResolver(),
        formulas=_FakeFormulaPort(),
        policy=_FakePolicyEnginePort(),
    )
    assert ctx.ingest is None


class _FakeIngestionPort:
    def ingest_case(self, case_id: str, run_no: int) -> IngestionReport:
        return IngestionReport(case_id=case_id, run_no=run_no)


def test_agent_context_accepts_an_ingestion_port() -> None:
    ctx = AgentContext(
        case=_EmptyCaseReader(),
        out=_RecordingWriter(),
        clock=_FakeClock(),
        budget=Budget(max_tokens=100, max_llm_calls=1, max_wall_s=30),
        llm=None,
        resolver=_FakeResolver(),
        formulas=_FakeFormulaPort(),
        policy=_FakePolicyEnginePort(),
        ingest=_FakeIngestionPort(),
    )
    report = ctx.ingest.ingest_case(_CASE_ID, 1)
    assert report.case_id == _CASE_ID and report.documents == ()


def test_upload_session_chunk_count_must_match_expected_size() -> None:
    with pytest.raises(ValueError, match="chunk_count"):
        UploadSession(
            session_id="SESSION-1",
            case_id=_CASE_ID,
            slot="BANK_STATEMENT",
            expected_size_bytes=10_000_000,
            chunk_size_bytes=5_242_880,
            chunk_count=1,
            expected_sha256="a" * 64,
            created_at=datetime(2026, 12, 1, tzinfo=UTC),
            expires_at=datetime(2026, 12, 2, tzinfo=UTC),
            state="OPEN",
        )


def test_upload_session_chunks_received_must_be_sorted_unique_in_range() -> None:
    session = UploadSession(
        session_id="SESSION-1",
        case_id=_CASE_ID,
        slot="BANK_STATEMENT",
        expected_size_bytes=10_000_000,
        chunk_size_bytes=5_242_880,
        chunk_count=2,
        chunks_received=(0, 1),
        expected_sha256="a" * 64,
        created_at=datetime(2026, 12, 1, tzinfo=UTC),
        expires_at=datetime(2026, 12, 2, tzinfo=UTC),
        state="ASSEMBLED",
    )
    assert session.chunks_received == (0, 1)
    with pytest.raises(ValueError, match="sorted and unique"):
        UploadSession.model_validate({**session.model_dump(), "chunks_received": (1, 0)})


def test_upload_chunk_ack_round_trip() -> None:
    ack = UploadChunkAck(
        session_id="SESSION-1", index=0, chunk_sha256="b" * 64, accepted=True, error_code=None
    )
    assert UploadChunkAck.model_validate_json(ack.model_dump_json()) == ack


def test_scan_signal_ev_id_must_be_kind_s() -> None:
    with pytest.raises(ValueError, match="kind S"):
        ScanSignal(
            ev_id=_EV_ID,
            doc_id="22222222-2222-2222-2222-222222222222",
            signal_kind="HIDDEN_TEXT_WHITE",
            page=3,
            severity="HIGH",
            detector_id="HIDDEN_TEXT_WHITE_V1",
            detail="white-on-white text",
        )


def test_scan_signal_accepts_kind_s_ev_id() -> None:
    s_ev_id = make_ev_id(_SHA, "S", 3, 1)
    signal = ScanSignal(
        ev_id=s_ev_id,
        doc_id="22222222-2222-2222-2222-222222222222",
        signal_kind="HIDDEN_TEXT_WHITE",
        page=3,
        severity="HIGH",
        detector_id="HIDDEN_TEXT_WHITE_V1",
        detail="white-on-white text",
    )
    assert signal.ev_id == s_ev_id


def test_ingestion_report_round_trip() -> None:
    report = IngestionReport(case_id=_CASE_ID, run_no=1)
    assert IngestionReport.model_validate_json(report.model_dump_json()) == report


def test_ingestion_issue_round_trip() -> None:
    issue = IngestionIssue(doc_id="22222222-2222-2222-2222-222222222222", code="DOC_MISSING")
    assert IngestionIssue.model_validate_json(issue.model_dump_json()) == issue


class _FakeOriginalFileStore:
    def __init__(self) -> None:
        self._files: dict[tuple[str, str], bytes] = {}

    def put_original(self, case_id: str, data: bytes) -> str:
        import hashlib

        sha = hashlib.sha256(data).hexdigest()
        self._files[(case_id, sha)] = data
        return sha

    def get_original(self, case_id: str, sha256: str) -> bytes:
        return self._files[(case_id, sha256)]


def test_fake_original_file_store_satisfies_protocol() -> None:
    store: OriginalFileStore = _FakeOriginalFileStore()
    sha = store.put_original(_CASE_ID, b"hello")
    assert store.get_original(_CASE_ID, sha) == b"hello"
    with pytest.raises(KeyError):
        store.get_original(_CASE_ID, "f" * 64)


class _FakeIngestionWriter:
    def __init__(self) -> None:
        self.written: list[object] = []

    def write_profile(self, profile: object) -> None:
        self.written.append(profile)

    def write_evidence(self, items: tuple[object, ...]) -> None:
        self.written.append(items)

    def write_bank_statement(self, stmt: object) -> None:
        self.written.append(stmt)

    def write_parsed(self, doc: object) -> None:
        self.written.append(doc)

    def write_scan_signals(self, signals: tuple[object, ...]) -> None:
        self.written.append(signals)

    def mark_document_done(self, doc_id: str, status: str) -> None:
        self.written.append((doc_id, status))


def test_fake_ingestion_writer_satisfies_protocol() -> None:
    writer: IngestionWriter = _FakeIngestionWriter()
    writer.mark_document_done("DOC-A001-01", "DONE")
    assert writer.written == [("DOC-A001-01", "DONE")]


def test_fake_ingestion_port_satisfies_protocol() -> None:
    port: IngestionPort = _FakeIngestionPort()
    report = port.ingest_case(_CASE_ID, 1)
    assert report.case_id == _CASE_ID


def test_agent_fn_shape_accepts_a_matching_callable() -> None:
    def run(ctx: AgentContext, agent_input: AgentInput) -> AgentOutput:
        return AgentOutput(
            case_id=agent_input.case_id,
            run_id=agent_input.run_id,
            agent=agent_input.agent,
            status=AgentStatus.OK,
            duration_ms=0,
        )

    fn: AgentFn = run
    assert callable(fn)
