"""The prompt registry: versioned prompt files, validated at load, rendered with hardening.

Owner: Saket. Allowed imports: PyYAML, contracts and the standard library. Status: IMPLEMENTED
(Week 3, W2-SK-07 part 1). Design: docs/architecture/llm/llm_layer_design.md section 4.

One file per prompt: `llm/prompts/<id>.v<N>.md`, YAML front matter then a body with a `SYSTEM:` part
and a `USER:` part. Rules, all checked when the file is loaded (a bad file refuses the whole
registry, so the worker never starts on a broken prompt):
- `id` and `version` match the file name; `tier` is SMALL or LARGE; `max_tokens` is 1 to 4096;
- every `{name}` in the body is declared in `variables`, and every declared variable is used;
- `data_variables` (document-derived text) are a subset of `variables`;
- the body has a SYSTEM part and a USER part.

Rendering: a missing, extra or non-text variable is an error. A data variable is wrapped by
`hardening.wrap_doc_data` with the evidence id at the same position in the request's
`evidence_ids` (the k-th data variable gets the k-th id), so document text only ever appears
inside an escaped, delimited block. Text is inserted in one pass, so a `{name}` inside a variable's
value is never expanded again. No prompt text is built anywhere else.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import yaml

from saakshya.contracts.llm import ModelTier
from saakshya.llm.hardening import HardeningError, wrap_doc_data

PROMPTS_DIR: Final = Path(__file__).parent / "prompts"
MAX_PROMPT_TOKENS: Final = 4096
_FILE_RE: Final = re.compile(r"^([a-z][a-z0-9_]{1,63})\.v([1-9][0-9]*)\.md$")
_NAME_RE: Final = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_SCHEMA_RE: Final = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
_PLACEHOLDER_RE: Final = re.compile(r"\{([a-z][a-z0-9_]*)\}")
_FRONT_RE: Final = re.compile(r"\A---\n(.*?)\n---\n(.*)\Z", re.DOTALL)
_KEYS: Final = frozenset(
    {"id", "version", "tier", "schema_name", "variables", "data_variables", "max_tokens"}
)


class PromptError(ValueError):
    """A prompt file or a render request is invalid. The message names the prompt, never data."""


@dataclass(frozen=True)
class RenderedPrompt:
    system: str
    user: str

    @property
    def text(self) -> str:
        """The canonical text that is hashed and cached."""
        return self.system + "\n\n" + self.user


@dataclass(frozen=True)
class PromptSpec:
    id: str
    version: int
    tier: ModelTier
    schema_name: str | None
    variables: tuple[str, ...]
    data_variables: tuple[str, ...]
    max_tokens: int
    system: str
    user: str

    def render(
        self, variables: Mapping[str, str | int], evidence_ids: Sequence[str]
    ) -> RenderedPrompt:
        """Fill the template. Raises `PromptError` on a missing, extra or wrong-typed variable."""
        given = set(variables)
        wanted = set(self.variables)
        if given != wanted:
            raise PromptError(f"{self.id}: variables must be exactly {sorted(wanted)}")
        if len(evidence_ids) < len(self.data_variables):
            raise PromptError(f"{self.id}: needs {len(self.data_variables)} evidence ids")
        values: dict[str, str] = {}
        for name in self.variables:
            value = variables[name]
            if isinstance(value, bool) or not isinstance(value, str | int):
                raise PromptError(f"{self.id}: variable {name} must be text or an integer")
            if name in self.data_variables and not isinstance(value, str):
                raise PromptError(f"{self.id}: data variable {name} must be text")
            values[name] = str(value)
        for position, name in enumerate(self.data_variables):
            try:
                values[name] = wrap_doc_data(evidence_ids[position], values[name])
            except HardeningError as exc:
                raise PromptError(f"{self.id}: evidence id for {name} is malformed") from exc

        def fill(template: str) -> str:
            return _PLACEHOLDER_RE.sub(lambda m: values.get(m.group(1), m.group(0)), template)

        return RenderedPrompt(system=fill(self.system), user=fill(self.user))


def _split_body(body: str, source: str) -> tuple[str, str]:
    if not body.startswith("SYSTEM:"):
        raise PromptError(f"{source}: the body must start with SYSTEM:")
    head, marker, tail = body[len("SYSTEM:") :].partition("\nUSER:")
    if not marker:
        raise PromptError(f"{source}: the body needs a USER: part")
    system, user = head.strip(), tail.strip()
    if not system or not user:
        raise PromptError(f"{source}: SYSTEM and USER must not be empty")
    return system, user


def parse_prompt(text: str, source: str) -> PromptSpec:
    """Parse and fully validate one prompt file. `source` is the file name."""
    match = _FILE_RE.fullmatch(source)
    if match is None:
        raise PromptError(f"{source}: file name must be <id>.v<N>.md")
    front = _FRONT_RE.match(text)
    if front is None:
        raise PromptError(f"{source}: missing front matter")
    try:
        meta = yaml.safe_load(front.group(1))
    except yaml.YAMLError as exc:
        raise PromptError(f"{source}: front matter is not valid YAML") from exc
    if (
        not isinstance(meta, dict)
        or set(meta) - _KEYS
        or not {"id", "version", "tier"} <= set(meta)
    ):
        raise PromptError(f"{source}: front matter keys are wrong")
    prompt_id, version = meta["id"], meta["version"]
    if prompt_id != match.group(1) or version != int(match.group(2)) or type(version) is not int:
        raise PromptError(f"{source}: id and version must match the file name")
    try:
        tier = ModelTier(meta["tier"])
    except ValueError as exc:
        raise PromptError(f"{source}: tier must be SMALL or LARGE") from exc
    max_tokens = meta.get("max_tokens", 800)
    if type(max_tokens) is not int or not 1 <= max_tokens <= MAX_PROMPT_TOKENS:
        raise PromptError(f"{source}: max_tokens must be 1 to {MAX_PROMPT_TOKENS}")
    schema_name = meta.get("schema_name")
    if schema_name is not None and (
        not isinstance(schema_name, str) or not _SCHEMA_RE.fullmatch(schema_name)
    ):
        raise PromptError(f"{source}: schema_name is malformed")
    variables = _names(meta.get("variables", []), source, "variables")
    data_variables = _names(meta.get("data_variables", []), source, "data_variables")
    if not set(data_variables) <= set(variables):
        raise PromptError(f"{source}: data_variables must be declared variables")
    system, user = _split_body(front.group(2).strip(), source)
    used = set(_PLACEHOLDER_RE.findall(system + "\n" + user))
    if used != set(variables):
        raise PromptError(f"{source}: placeholders and declared variables differ")
    return PromptSpec(
        id=prompt_id,
        version=version,
        tier=tier,
        schema_name=schema_name,
        variables=variables,
        data_variables=data_variables,
        max_tokens=max_tokens,
        system=system,
        user=user,
    )


def _names(raw: object, source: str, field: str) -> tuple[str, ...]:
    if not isinstance(raw, list) or not all(
        isinstance(n, str) and _NAME_RE.fullmatch(n) for n in raw
    ):
        raise PromptError(f"{source}: {field} must be a list of names")
    if len(set(raw)) != len(raw):
        raise PromptError(f"{source}: {field} has duplicates")
    return tuple(raw)


class PromptRegistry:
    """All prompts, by (id, version). A version is never upgraded silently."""

    def __init__(self, specs: Iterable[PromptSpec]) -> None:
        self._specs: dict[tuple[str, int], PromptSpec] = {}
        for spec in specs:
            key = (spec.id, spec.version)
            if key in self._specs:
                raise PromptError(f"duplicate prompt {spec.id} v{spec.version}")
            self._specs[key] = spec

    def get(self, prompt_id: str, version: int) -> PromptSpec:
        spec = self._specs.get((prompt_id, version))
        if spec is None:
            raise PromptError(f"unknown prompt {prompt_id} v{version}")
        return spec

    def latest_version(self, prompt_id: str) -> int:
        versions = [v for (pid, v) in self._specs if pid == prompt_id]
        if not versions:
            raise PromptError(f"unknown prompt {prompt_id}")
        return max(versions)


def load_registry(directory: Path = PROMPTS_DIR) -> PromptRegistry:
    """Read every `<id>.v<N>.md` in `directory`. Other files are ignored. One invalid prompt raises
    `PromptError`, so the process refuses to start on a broken registry."""
    specs = [
        parse_prompt(path.read_text(encoding="utf-8"), path.name)
        for path in sorted(directory.glob("*.md"))
        if _FILE_RE.fullmatch(path.name) or path.name.count(".v")
    ]
    return PromptRegistry(specs)
