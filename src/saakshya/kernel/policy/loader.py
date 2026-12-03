"""Load a policy from TEXT (never from a path): safe YAML only, then validate.

Owner: Saket. Allowed imports: PyYAML, pydantic and the standard library. Status: IMPLEMENTED.

The orchestrator reads `config/policy/*.yaml` once at worker start and passes the text in, so this
module does no file or clock access. Rejected before validation even starts: files that are too
large, empty, not UTF-8, containing a NUL byte, YAML tags, anchors or aliases, duplicate keys,
dates, floats (write ratios as strings like "0.10"), and unknown keys.
"""

from __future__ import annotations

from typing import Final

import yaml
from pydantic import ValidationError
from yaml.constructor import ConstructorError
from yaml.events import AliasEvent, NodeEvent
from yaml.nodes import MappingNode

from saakshya.kernel.policy.errors import (
    E_POL_INVALID_FILE,
    E_POL_LIMIT_EXCEEDED,
    PolicyInvalid,
)
from saakshya.kernel.policy.schema import PolicyBundle, RawPolicyFile
from saakshya.kernel.policy.validate import validate_policy

MAX_POLICY_BYTES: Final = 256 * 1024
_FLOAT_TAG: Final = "tag:yaml.org,2002:float"
_TIMESTAMP_TAG: Final = "tag:yaml.org,2002:timestamp"


class _StrictLoader(yaml.SafeLoader):
    """SafeLoader that refuses duplicate keys, floats and timestamps."""

    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[object, object]:
        if isinstance(node, MappingNode):
            seen: set[object] = set()
            for key_node, _ in node.value:
                key = self.construct_object(key_node, deep=True)
                if key in seen:
                    raise ConstructorError(
                        None, None, f"duplicate key {key!r}", key_node.start_mark
                    )
                seen.add(key)
        return super().construct_mapping(node, deep=deep)


def _reject_float(loader: yaml.SafeLoader, node: yaml.Node) -> object:
    raise ConstructorError(
        None, None, 'floats are not allowed; write ratios as strings like "0.10"', node.start_mark
    )


def _reject_timestamp(loader: yaml.SafeLoader, node: yaml.Node) -> object:
    raise ConstructorError(None, None, "dates are not allowed; quote the value", node.start_mark)


_StrictLoader.add_constructor(_FLOAT_TAG, _reject_float)
_StrictLoader.add_constructor(_TIMESTAMP_TAG, _reject_timestamp)


def _scan_events(text: str) -> None:
    """Reject explicit tags, anchors and aliases (alias bombs, type smuggling)."""
    for event in yaml.parse(text, Loader=yaml.SafeLoader):
        if isinstance(event, AliasEvent):
            raise PolicyInvalid(E_POL_INVALID_FILE, "YAML aliases are not allowed")
        if isinstance(event, NodeEvent) and getattr(event, "anchor", None):
            raise PolicyInvalid(E_POL_INVALID_FILE, "YAML anchors are not allowed")
        if getattr(event, "tag", None):
            raise PolicyInvalid(E_POL_INVALID_FILE, "YAML tags are not allowed")


def load_policy_from_text(text: str) -> PolicyBundle:
    """Parse, validate and hash a policy. Raises `PolicyInvalid` (E-POL-*) on any fault."""
    if not text.strip():
        raise PolicyInvalid(E_POL_INVALID_FILE, "policy file is empty")
    if "\x00" in text:
        raise PolicyInvalid(E_POL_INVALID_FILE, "policy file contains a NUL byte")
    try:
        size = len(text.encode("utf-8"))
    except UnicodeEncodeError as exc:
        raise PolicyInvalid(E_POL_INVALID_FILE, "policy text is not valid Unicode") from exc
    if size > MAX_POLICY_BYTES:
        raise PolicyInvalid(
            E_POL_LIMIT_EXCEEDED, f"policy file larger than {MAX_POLICY_BYTES} bytes"
        )
    try:
        _scan_events(text)
        data = yaml.load(text, Loader=_StrictLoader)  # noqa: S506 - _StrictLoader derives SafeLoader
    except yaml.YAMLError as exc:
        raise PolicyInvalid(E_POL_INVALID_FILE, f"YAML error: {type(exc).__name__}") from exc
    if not isinstance(data, dict):
        raise PolicyInvalid(E_POL_INVALID_FILE, "top level must be a mapping")
    try:
        raw = RawPolicyFile.model_validate(data)
    except ValidationError as exc:
        where = "; ".join(
            ".".join(str(p) for p in e["loc"]) + f" ({e['type']})" for e in exc.errors()[:5]
        )
        raise PolicyInvalid(E_POL_INVALID_FILE, f"schema errors at: {where}") from exc
    return validate_policy(raw)


def load_policy_from_bytes(data: bytes) -> PolicyBundle:
    """Same as `load_policy_from_text` for raw bytes; rejects non-UTF-8 input."""
    if len(data) > MAX_POLICY_BYTES:
        raise PolicyInvalid(
            E_POL_LIMIT_EXCEEDED, f"policy file larger than {MAX_POLICY_BYTES} bytes"
        )
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise PolicyInvalid(E_POL_INVALID_FILE, "policy file is not valid UTF-8") from exc
    return load_policy_from_text(text)
