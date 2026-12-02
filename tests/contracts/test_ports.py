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
from saakshya.contracts.metrics import Metric
from saakshya.contracts.objections import Objection
from saakshya.contracts.policy import PolicyBundle, PolicyResult
from saakshya.contracts.ports import (
    AgentFn,
    AgentWriter,
    CaseReader,
    Clock,
    EvidenceResolver,
    LLMPort,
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
        self, bundle: PolicyBundle, facts: Mapping[str, str | int | bool]
    ) -> tuple[PolicyResult, ...]:
        return ()


class _FakeLLMPort:
    def generate_text(
        self, prompt_id: str, variables: Mapping[str, str], ev_ids: tuple[str, ...]
    ) -> LLMResult:
        raise NotImplementedError

    def generate_structured(
        self, prompt_id: str, variables: Mapping[str, str], schema_name: str
    ) -> dict[str, object]:
        raise NotImplementedError


def test_fake_llm_port_satisfies_protocol() -> None:
    llm: LLMPort = _FakeLLMPort()
    assert llm is not None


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
