"""IngestLimits: defaults equal the approved spec and config/app.yaml; bad values are rejected."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest
import yaml

from saakshya.ingestion.validate.limits import IngestLimits

pytestmark = pytest.mark.unit

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_defaults_match_the_spec_written_out_by_hand() -> None:
    limits = IngestLimits()
    assert limits.max_file_bytes == 26_214_400  # 25 MiB
    assert limits.max_pages == 300
    assert limits.parse_timeout_s == 120
    assert (
        limits.ocr_page_timeout_s == 30
    )  # CCR-001 Addendum D.1 (spike S2: worst page 7.0 s, 4x margin)
    assert limits.parse_memory_bytes == 2_147_483_648  # 2 GiB
    assert limits.ocr_dpi == 300
    assert limits.ocr_min_confidence == 70
    assert limits.max_password_attempts == 3
    # Structure caps accepted in CCR-001 Addendum B.1/B.2 (spike S1): 128 MiB and 200,000 objects.
    assert limits.max_decompressed_stream_bytes == 134_217_728
    assert limits.max_pdf_objects == 200_000


# Empty since config/app.yaml gained both structure caps (contracts 0.2.4): every limit is compared.
PROVISIONAL_NOT_YET_IN_CONFIG: frozenset[str] = frozenset()


def test_defaults_match_config_app_yaml() -> None:
    """Every limit must equal the value in config/app.yaml. The two structure caps were once skipped
    while config lacked them; config has had both since contracts 0.2.4, so all limits are compared."""
    config = yaml.safe_load((REPO_ROOT / "config" / "app.yaml").read_text(encoding="utf-8"))
    ingestion = config["ingestion"]
    limits = IngestLimits()
    compared = 0
    for f in dataclasses.fields(limits):
        if f.name not in ingestion:
            assert f.name in PROVISIONAL_NOT_YET_IN_CONFIG, f"{f.name} missing from config"
            continue
        assert ingestion[f.name] == getattr(limits, f.name), f.name
        compared += 1
    assert compared >= 7  # the seven limits config has had since v0.1


def test_is_frozen() -> None:
    limits = IngestLimits()
    with pytest.raises(dataclasses.FrozenInstanceError):
        limits.max_pages = 1  # type: ignore[misc]


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("max_pages", 0),
        ("max_pages", -1),
        ("max_file_bytes", True),
        ("parse_timeout_s", "120"),
        ("ocr_page_timeout_s", 0),
        ("ocr_page_timeout_s", -30),
        ("ocr_page_timeout_s", "30"),
        ("ocr_page_timeout_s", 30.0),
        ("ocr_page_timeout_s", True),
        ("ocr_min_confidence", 101),
        ("ocr_min_confidence", 0),
        ("max_password_attempts", 3.0),
        ("max_decompressed_stream_bytes", 0),
        ("max_decompressed_stream_bytes", False),
        ("max_pdf_objects", -5),
        ("max_pdf_objects", "200000"),
    ],
)
def test_rejects_bad_values(name: str, value: object) -> None:
    with pytest.raises(ValueError, match=name):
        IngestLimits(**{name: value})  # type: ignore[arg-type]


def test_accepts_small_custom_limits_for_tests() -> None:
    assert IngestLimits(max_file_bytes=10, max_pages=1).max_file_bytes == 10
