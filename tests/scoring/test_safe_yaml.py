"""T-SCR-01..06: the strict YAML loader."""

from __future__ import annotations

import pytest
import yaml

from saakshya.kernel.scoring.safe_yaml import YamlRejected, strict_load


def test_t_scr_01_plain_values_load() -> None:
    assert strict_load('a: 1\nb: "1.25"\nc: [x, null]\nd: true\n') == {
        "a": 1,
        "b": "1.25",
        "c": ["x", None],
        "d": True,
    }


@pytest.mark.parametrize(
    "text",
    ["a: 1\na: 2\n", "outer:\n  k: 1\n  k: 2\n", "- {x: 1, x: 2}\n"],
)
def test_t_scr_02_duplicate_keys_rejected(text: str) -> None:
    with pytest.raises(YamlRejected, match="duplicate key"):
        strict_load(text)


@pytest.mark.parametrize("value", ["1.25", "1.0e+3", "-0.5", ".inf", "-.inf", ".nan", "1_000.5"])
def test_t_scr_03_floats_rejected(value: str) -> None:
    with pytest.raises(YamlRejected, match="floating-point"):
        strict_load(f"x: {value}\n")


@pytest.mark.parametrize(
    "text",
    [
        "x: !!python/object/apply:os.system ['true']\n",
        "x: !!python/name:builtins.print\n",
        "x: !custom 1\n",
    ],
)
def test_t_scr_04_tags_rejected(text: str) -> None:
    with pytest.raises(YamlRejected):
        strict_load(text)


def test_t_scr_03b_yaml11_reads_1e3_as_text_and_the_schema_refuses_it() -> None:
    # YAML 1.1 has no float form without a dot, so "1e3" is a string here; schema.Number then rejects it.
    assert strict_load("x: 1e3\n") == {"x": "1e3"}


def test_t_scr_05_dates_and_syntax_errors_rejected() -> None:
    with pytest.raises(YamlRejected, match="timestamp"):
        strict_load("d: 2026-12-01\n")
    with pytest.raises(YamlRejected, match="invalid YAML"):
        strict_load("a: [1, 2\n")


def test_t_scr_06_global_safe_loader_is_not_modified() -> None:
    assert yaml.safe_load("a: 1\na: 2\nb: 1.5\n") == {"a": 2, "b": 1.5}
