"""The Ollama engine: renders a registered prompt, calls a local model, validates, re-asks once.

Owner: Saket. Allowed imports: httpx, pydantic, structlog, contracts and the standard library.
Status: IMPLEMENTED (Week 3, W2-SK-07 part 2). Tested against a fake HTTP layer and a real local
socket; NOT yet run against a live model in a test (the live smoke run is recorded separately).

It implements `budgeted.LlmEngine`. Everything the cache key needs is fixed in `prepare`, which
does NO I/O (replay mode calls it with no server running): prompt, tier, token limit, schema,
options, the pinned model digest. `run` is the only method that touches the network.

The digest is PINNED in the configuration, not read at call time. `run` checks once per model that
the server reports the same digest for the configured name; a different or missing digest is
`E-LLM-003` and no answer from that model is used, so a silently swapped model can never fill the
cache. Failures are values, never exceptions:

| what happened                              | status   | code       |
| server unreachable, 5xx, bad request       | FAILED   | E-LLM-001  |
| HTTP timeout                               | FALLBACK | E-LLM-002  |
| model not pulled, 404, digest differs      | FAILED   | E-LLM-003  |
| invalid after the one re-ask, or a float   | FALLBACK | E-LLM-004  |
| empty or unusable answer                   | FALLBACK | E-LLM-006  |
| prompt too long for the context            | FAILED   | E-LLM-007  |
| unknown prompt, version, variable or schema | FAILED   | E-LLM-008  |

The last row has no code of its own in the catalogue; a dedicated code needs a contract change
request. Nothing here logs prompt text, document text or model output: only ids and counts.
"""

from __future__ import annotations

import json
import math
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Final

import httpx
import structlog
from pydantic import BaseModel, ValidationError

from saakshya.contracts.llm import LLMRequest, LLMResult, LLMStatus, ModelTier
from saakshya.llm.budgeted import Prepared
from saakshya.llm.error_codes import (
    E_LLM_EMPTY_OUTPUT,
    E_LLM_INPUT_TOO_LONG,
    E_LLM_MODEL_MISSING,
    E_LLM_PROMPT_INVALID,
    E_LLM_SCHEMA_INVALID,
    E_LLM_TIMEOUT,
    E_LLM_UNREACHABLE,
)
from saakshya.llm.keys import prompt_hash
from saakshya.llm.limits import RegistryLimits, effective_limits
from saakshya.llm.registry import PromptError, PromptRegistry

log = structlog.get_logger(__name__)
MAX_ERRORS_IN_RE_ASK: Final = 5


@dataclass(frozen=True)
class ModelSpec:
    """One pinned model: the name the server knows and the digest it must report."""

    name: str
    digest: str

    @property
    def bare_digest(self) -> str:
        return self.digest.removeprefix("sha256:").lower()


@dataclass(frozen=True)
class OllamaConfig:
    base_url: str
    models: Mapping[ModelTier, ModelSpec]
    num_ctx: int = 4096
    seed: int = 42
    timeout_small_s: float = 60.0
    timeout_large_s: float = 180.0
    chars_per_token: int = 3
    """[ESTIMATE] a prompt is refused if ceil(chars / this) plus the answer limit exceeds the
    context. A low number is the safe side; measure it on the chosen model in the benchmark."""

    def timeout_for(self, tier: ModelTier) -> float:
        return self.timeout_small_s if tier is ModelTier.SMALL else self.timeout_large_s


@dataclass(frozen=True)
class OllamaPrepared(Prepared):
    system: str = ""
    user: str = ""
    model_name: str = ""
    schema_name: str | None = None
    extras: Mapping[str, str] = field(default_factory=dict)


def _failed(code: str) -> LLMResult:
    return LLMResult(status=LLMStatus.FAILED, error_code=code)


def _fallback(
    code: str, p: Prepared, *, tokens_in: int = 0, tokens_out: int = 0, ms: int = 0
) -> LLMResult:
    return LLMResult(
        status=LLMStatus.FALLBACK,
        error_code=code,
        model_digest=p.model_digest,
        prompt_hash=p.prompt_hash,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        duration_ms=ms,
    )


def _count(value: object) -> int:
    return value if type(value) is int and value >= 0 else 0


def _summarise(exc: ValidationError) -> str:
    """Field names and error kinds only. Never the offending value (it may be document text)."""
    parts = [
        ".".join(str(p) for p in err["loc"]) + f" ({err['type']})"
        for err in exc.errors(include_input=False)[:MAX_ERRORS_IN_RE_ASK]
    ]
    return "; ".join(parts) or "the structure"


class OllamaEngine:
    """`LlmEngine` over a local Ollama server."""

    def __init__(
        self,
        registry: PromptRegistry,
        config: OllamaConfig,
        schemas: Mapping[str, type[BaseModel]],
        *,
        transport: httpx.BaseTransport | None = None,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._registry = registry
        self._config = config
        self._schemas = dict(schemas)
        self._monotonic = monotonic
        self._verified: set[str] = set()
        self._client = httpx.Client(
            base_url=config.base_url, transport=transport, follow_redirects=False
        )

    def close(self) -> None:
        self._client.close()

    # ---- prepare: no I/O ----------------------------------------------------------------

    def prepare(self, req: LLMRequest, *, structured: bool) -> Prepared | LLMResult:
        try:
            spec = self._registry.get(req.prompt_id, req.prompt_version)
        except PromptError:
            log.warning("llm.prompt_error", prompt_id=req.prompt_id)
            return _failed(E_LLM_PROMPT_INVALID)
        limits = effective_limits(RegistryLimits(spec.tier, spec.max_tokens), req)
        if limits.tier_mismatch:
            log.info(
                "llm.tier_mismatch",
                prompt_id=req.prompt_id,
                requested_tier=req.tier.value,
                registry_tier=limits.tier.value,
            )
        model = self._config.models.get(limits.tier)
        if model is None:
            return _failed(E_LLM_MODEL_MISSING)
        try:
            rendered = spec.render(req.variables, req.evidence_ids)
        except PromptError:
            log.warning("llm.prompt_error", prompt_id=req.prompt_id)
            return _failed(E_LLM_PROMPT_INVALID)
        schema: dict[str, Any] | None = None
        if structured:
            model_cls = self._schemas.get(spec.schema_name or "")
            if model_cls is None or req.schema_name not in (None, spec.schema_name):
                log.warning("llm.schema_unknown", prompt_id=req.prompt_id)
                return _failed(E_LLM_PROMPT_INVALID)
            try:
                schema = model_cls.model_json_schema()
            except Exception as exc:  # a broken schema class is a prompt problem, not a network one
                log.error("llm.schema_error", prompt_id=req.prompt_id, error=type(exc).__name__)
                return _failed(E_LLM_PROMPT_INVALID)
        estimated = math.ceil(len(rendered.text) / self._config.chars_per_token)
        if estimated + limits.max_tokens > self._config.num_ctx:
            return _failed(E_LLM_INPUT_TOO_LONG)
        return OllamaPrepared(
            prompt_text=rendered.text,
            prompt_hash=prompt_hash(rendered.text),
            schema=schema,
            options={
                "temperature": 0,
                "seed": self._config.seed,
                "num_ctx": self._config.num_ctx,
                "think": False,
            },
            model_digest=model.digest,
            max_tokens=limits.max_tokens,
            tier=limits.tier,
            prompt_id=spec.id,
            prompt_version=spec.version,
            system=rendered.system,
            user=rendered.user,
            model_name=model.name,
            schema_name=spec.schema_name if structured else None,
        )

    # ---- run: the only network access ---------------------------------------------------

    def run(self, prepared: Prepared) -> LLMResult:
        if not isinstance(prepared, OllamaPrepared):
            return _failed(E_LLM_UNREACHABLE)
        started = self._monotonic()
        try:
            refused = self._verify_model(prepared)
            if refused is not None:
                return refused
            return self._ask(prepared, started)
        except httpx.TimeoutException:
            return _fallback(E_LLM_TIMEOUT, prepared, ms=self._ms(started))
        except httpx.HTTPError:
            return _failed(E_LLM_UNREACHABLE)
        except Exception as exc:  # the message may hold document text: log the type only
            log.error("llm.engine_error", prompt_id=prepared.prompt_id, error=type(exc).__name__)
            return _failed(E_LLM_UNREACHABLE)

    def _ms(self, started: float) -> int:
        return max(0, int((self._monotonic() - started) * 1000))

    def _verify_model(self, p: OllamaPrepared) -> LLMResult | None:
        """Once per model: the server must report the pinned digest for the configured name."""
        if p.model_name in self._verified:
            return None
        response = self._client.get("/api/tags", timeout=self._config.timeout_for(p.tier))
        if response.status_code != 200:
            return _failed(E_LLM_UNREACHABLE)
        models = response.json().get("models", [])
        pinned = self._config.models[p.tier].bare_digest
        for entry in models if isinstance(models, list) else []:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("name", ""))
            if name in (p.model_name, p.model_name + ":latest"):
                if str(entry.get("digest", "")).removeprefix("sha256:").lower() == pinned:
                    self._verified.add(p.model_name)
                    return None
                log.error("llm.digest_mismatch", model=p.model_name)
                return _failed(E_LLM_MODEL_MISSING)
        return _failed(E_LLM_MODEL_MISSING)

    def _chat(self, p: OllamaPrepared, messages: list[dict[str, str]]) -> httpx.Response:
        payload: dict[str, Any] = {
            "model": p.model_name,
            "messages": messages,
            "stream": False,
            "think": False,
            "options": {
                "temperature": 0,
                "seed": self._config.seed,
                "num_ctx": self._config.num_ctx,
                "num_predict": p.max_tokens,
            },
        }
        if p.schema is not None:
            payload["format"] = p.schema
        return self._client.post(
            "/api/chat", json=payload, timeout=self._config.timeout_for(p.tier)
        )

    def _ask(self, p: OllamaPrepared, started: float) -> LLMResult:
        messages = [
            {"role": "system", "content": p.system},
            {"role": "user", "content": p.user},
        ]
        tokens_in = tokens_out = 0
        model_cls = self._schemas.get(p.schema_name or "") if p.schema_name else None
        for attempt in (1, 2):
            response = self._chat(p, messages)
            if response.status_code == 404:
                return _failed(E_LLM_MODEL_MISSING)
            if response.status_code != 200:
                return _failed(E_LLM_UNREACHABLE)
            content, used_in, used_out = self._unpack(response)
            tokens_in += used_in
            tokens_out += used_out
            ms = self._ms(started)
            if content is None or not content.strip():
                return _fallback(
                    E_LLM_EMPTY_OUTPUT, p, tokens_in=tokens_in, tokens_out=tokens_out, ms=ms
                )
            if model_cls is None:
                return self._ok(p, tokens_in, tokens_out, ms, text=content)
            try:
                data = model_cls.model_validate(json.loads(content), strict=True)
                return self._ok(p, tokens_in, tokens_out, ms, parsed=data.model_dump(mode="json"))
            except (ValidationError, ValueError) as exc:
                if attempt == 2:
                    break
                why = (
                    _summarise(exc)
                    if isinstance(exc, ValidationError)
                    else "the answer was not valid JSON"
                )
                messages = [
                    *messages,
                    {"role": "assistant", "content": content},
                    {
                        "role": "user",
                        "content": "Your answer did not match the required structure: "
                        f"{why}. Reply again with only valid JSON that matches it.",
                    },
                ]
        return _fallback(
            E_LLM_SCHEMA_INVALID,
            p,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            ms=self._ms(started),
        )

    @staticmethod
    def _unpack(response: httpx.Response) -> tuple[str | None, int, int]:
        try:
            body = response.json()
        except ValueError:
            return None, 0, 0
        if not isinstance(body, dict):
            return None, 0, 0
        message = body.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        return (
            content if isinstance(content, str) else None,
            _count(body.get("prompt_eval_count")),
            _count(body.get("eval_count")),
        )

    @staticmethod
    def _ok(
        p: Prepared,
        tokens_in: int,
        tokens_out: int,
        ms: int,
        *,
        text: str | None = None,
        parsed: dict[str, Any] | None = None,
    ) -> LLMResult:
        try:
            return LLMResult(
                status=LLMStatus.OK,
                text=text,
                parsed_json=parsed,
                model_digest=p.model_digest,
                prompt_hash=p.prompt_hash,
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                duration_ms=ms,
            )
        except ValueError:  # e.g. the contract refuses a float in parsed_json
            return _fallback(
                E_LLM_SCHEMA_INVALID, p, tokens_in=tokens_in, tokens_out=tokens_out, ms=ms
            )


__all__ = ["ModelSpec", "OllamaConfig", "OllamaEngine", "OllamaPrepared"]
