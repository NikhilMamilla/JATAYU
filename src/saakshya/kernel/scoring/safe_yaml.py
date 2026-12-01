"""A small, strict YAML loader for configuration text.

Owner: Rishith. Built on `yaml.SafeLoader` (no Python object tags) plus three refusals:
duplicate mapping keys, floating-point scalars (FC-1: write ratios as quoted decimal strings, e.g. "1.25"),
and dates/timestamps (not used in the scorecard; refusing them avoids silent type changes).
The global SafeLoader is never modified: constructors are registered on a private subclass.
"""

from __future__ import annotations

from typing import Any

import yaml


class YamlRejected(ValueError):
    """The YAML text uses something this loader refuses. The message says what and where."""


class _StrictLoader(yaml.SafeLoader):
    pass


def _where(node: yaml.Node) -> str:
    mark = node.start_mark
    return f"line {mark.line + 1}, column {mark.column + 1}"


def _mapping_without_duplicates(loader: _StrictLoader, node: yaml.MappingNode) -> dict[Any, Any]:
    loader.flatten_mapping(node)
    result: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=True)
        if key in result:
            raise YamlRejected(f"duplicate key {key!r} at {_where(key_node)}")
        result[key] = loader.construct_object(value_node, deep=True)
    return result


def _refuse_binary_number(loader: _StrictLoader, node: yaml.Node) -> Any:
    raise YamlRejected(
        f'floating-point number at {_where(node)}: write it as a quoted decimal string, e.g. "1.25"'
    )


def _refuse_timestamp(loader: _StrictLoader, node: yaml.Node) -> Any:
    raise YamlRejected(f"date/timestamp at {_where(node)} is not allowed; quote it if it is text")


_StrictLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping_without_duplicates
)
_StrictLoader.add_constructor("tag:yaml.org,2002:float", _refuse_binary_number)
_StrictLoader.add_constructor("tag:yaml.org,2002:timestamp", _refuse_timestamp)


def strict_load(text: str) -> Any:
    """Parse one YAML document. Raises YamlRejected for refused constructs and for YAML syntax errors."""
    try:
        return yaml.load(text, Loader=_StrictLoader)  # noqa: S506 - _StrictLoader is a SafeLoader subclass
    except YamlRejected:
        raise
    except yaml.YAMLError as exc:
        raise YamlRejected(f"invalid YAML: {exc}") from exc
