"""T-LLM-90..: the Ollama compose service stays private, pinned and off by default.

These read `docker/docker-compose.yml` as text; they start nothing and pull nothing.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

pytestmark = pytest.mark.unit
ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "docker" / "docker-compose.yml"
PINNED = re.compile(r"^ollama/ollama:[0-9][0-9.]*@sha256:[0-9a-f]{64}$")
WEIGHT_SUFFIXES = (".gguf", ".safetensors", ".onnx", ".pt", ".pfx", ".bin")


@pytest.fixture(scope="module")
def compose() -> dict[str, Any]:
    data = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def llm_services(compose: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {n: s for n, s in compose["services"].items() if "ollama" in str(s.get("image", ""))}


def test_t_llm_90_there_is_an_ollama_service_and_a_model_pull_helper(
    compose: dict[str, Any],
) -> None:
    assert {"ollama", "ollama-pull"} <= set(llm_services(compose))


def test_t_llm_91_every_ollama_image_is_pinned_by_digest_not_tag(compose: dict[str, Any]) -> None:
    for name, service in llm_services(compose).items():
        assert PINNED.fullmatch(service["image"]), name


def test_t_llm_92_no_ollama_service_publishes_a_port(compose: dict[str, Any]) -> None:
    for name, service in llm_services(compose).items():
        assert "ports" not in service, name
        assert service.get("network_mode") != "host", name


def test_t_llm_93_ollama_runs_only_under_a_profile_so_up_and_ci_never_start_it(
    compose: dict[str, Any],
) -> None:
    for name, service in llm_services(compose).items():
        assert service.get("profiles"), f"{name} has no profile"
    default_services = [n for n, s in compose["services"].items() if not s.get("profiles")]
    assert default_services == ["dev"]  # the only service `up` and CI touch


def test_t_llm_94_the_server_sits_on_an_internal_network_only(compose: dict[str, Any]) -> None:
    server = compose["services"]["ollama"]
    networks = server["networks"]
    assert list(networks) == ["llm_internal"] or networks == ["llm_internal"]
    assert compose["networks"]["llm_internal"]["internal"] is True


def test_t_llm_95_only_the_pull_helper_may_reach_the_internet_and_it_has_no_server_role(
    compose: dict[str, Any],
) -> None:
    helper = compose["services"]["ollama-pull"]
    assert "llm_internal" not in (helper.get("networks") or [])
    assert helper["profiles"] == ["llm-pull"]
    # No model is chosen by default, and a `:?` required variable must never be used: it would break
    # every compose command (make check, CI) even with the profile off.
    assert helper["environment"]["OLLAMA_MODEL"] == "${OLLAMA_MODEL:-}"
    script = " ".join(helper["command"])
    assert 'test -n "$$OLLAMA_MODEL"' in script and "exit 2" in script
    code_lines = [
        line
        for line in COMPOSE.read_text(encoding="utf-8").splitlines()
        if not line.strip().startswith("#")
    ]
    assert not any(":?" in line for line in code_lines)


def test_t_llm_96_models_live_in_a_named_volume_never_in_the_repo(compose: dict[str, Any]) -> None:
    for name, service in llm_services(compose).items():
        for mount in service.get("volumes", []):
            source = str(mount).split(":")[0]
            assert source in compose["volumes"], f"{name} mounts a path, not a named volume"
    tracked = [p for p in ROOT.rglob("*") if p.suffix in WEIGHT_SUFFIXES and ".git" not in p.parts]
    assert tracked == [] or all("node_modules" in p.parts or ".venv" in p.parts for p in tracked)


def test_t_llm_97_the_gpu_file_uses_the_same_digest(compose: dict[str, Any]) -> None:
    gpu = yaml.safe_load((ROOT / "docker" / "docker-compose.gpu.yml").read_text(encoding="utf-8"))
    assert gpu["services"]["ollama"]["image"] == compose["services"]["ollama"]["image"]
