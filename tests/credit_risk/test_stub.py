"""T-CR-01..07: the honest Credit-Risk stub (checked against contracts 1.0.0)."""

from __future__ import annotations

import ast
import inspect
from pathlib import Path
from typing import Any

import pytest

from saakshya.agents.credit_risk import agent
from saakshya.contracts.agent_io import AgentContext, AgentInput, AgentOutput, Budget
from saakshya.contracts.enums import AgentName, AgentStatus
from saakshya.contracts.ports import AgentFn


class Untouchable:
    """Fails the test on ANY use: attribute access or call. Stands in for ports the stub must not use."""

    def __init__(self, name: str) -> None:
        object.__setattr__(self, "_name", name)

    def __getattr__(self, attr: str) -> Any:
        pytest.fail(f"the stub touched ctx.{object.__getattribute__(self, '_name')}.{attr}")

    def __call__(self, *args: object, **kwargs: object) -> Any:
        pytest.fail(f"the stub called ctx.{object.__getattribute__(self, '_name')}")


def _ctx() -> AgentContext:
    return AgentContext(
        case=Untouchable("case"),  # type: ignore[arg-type]
        out=Untouchable("out"),  # type: ignore[arg-type]
        clock=Untouchable("clock"),  # type: ignore[arg-type]
        budget=Budget(max_tokens=0, max_llm_calls=0, max_wall_s=120),
        llm=Untouchable("llm"),  # type: ignore[arg-type]
        resolver=Untouchable("resolver"),  # type: ignore[arg-type]
        formulas=Untouchable("formulas"),  # type: ignore[arg-type]
        policy=Untouchable("policy"),  # type: ignore[arg-type]
    )


def _input(case_id: str = "CASE-A001", run_no: int = 1) -> AgentInput:
    return AgentInput(
        case_id=case_id,
        run_id=f"RUN-{case_id}-{run_no}",
        run_no=run_no,
        agent=AgentName.CREDIT_RISK,
        correlation_id="corr-0001",
        policy_hash="a" * 64,
        budget=Budget(max_tokens=0, max_llm_calls=0, max_wall_s=120),
        attempt=1,
    )


def test_t_cr_01_stub_is_labelled_as_a_stub() -> None:
    assert agent.IS_STUB is True
    first_line = inspect.getsource(agent).splitlines()[0]
    assert first_line == "# STUB: replaced in Week 2 by the real agent"


def test_t_cr_02_output_validates_against_the_agent_output_contract() -> None:
    out = agent.run(_ctx(), _input())
    assert isinstance(out, AgentOutput)
    assert AgentOutput.model_validate(out.model_dump()) == out
    assert AgentOutput.model_validate_json(out.model_dump_json()) == out
    assert (out.agent, out.status) == (AgentName.CREDIT_RISK, AgentStatus.OK)


def test_t_cr_03_nothing_is_fabricated() -> None:
    out = agent.run(_ctx(), _input())
    assert out.findings == ()
    assert out.metrics == ()
    assert out.objections == ()
    assert out.messages == ()
    assert out.risk_assessment is None
    assert out.llm_calls == ()
    assert out.errors == ()


def test_t_cr_04_never_touches_llm_writer_reader_or_clock() -> None:
    # Every port in the context is an Untouchable: any use fails the test inside run().
    agent.run(_ctx(), _input())


@pytest.mark.parametrize(("case_id", "run_no"), [("CASE-B001", 1), ("CASE-C001", 3)])
def test_t_cr_05_echoes_case_and_run(case_id: str, run_no: int) -> None:
    out = agent.run(_ctx(), _input(case_id, run_no))
    assert out.case_id == case_id
    assert out.run_id == f"RUN-{case_id}-{run_no}"


def test_t_cr_06_has_the_agent_fn_shape() -> None:
    fn: AgentFn = agent.run
    params = list(inspect.signature(fn).parameters)
    assert params == ["ctx", "inp"]


FORBIDDEN = ("llm", "store", "ingestion", "orchestrator", "api")


def test_t_cr_07_stub_package_does_not_import_llm_store_ingestion_orchestrator_or_api() -> None:
    # Every module of the credit_risk package; relative imports are resolved to absolute names first.
    package = ["saakshya", "agents", "credit_risk"]
    imported: list[str] = []
    for path in sorted(Path(agent.__file__).parent.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                imported += [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                base = package[: len(package) - node.level + 1] if node.level else []
                imported.append(".".join([*base, *(node.module or "").split(".")]).strip("."))
    assert any(name.startswith("saakshya.contracts") for name in imported)
    bad = [n for n in imported if n.split(".")[:2] in [["saakshya", f] for f in FORBIDDEN]]
    assert bad == [], bad
