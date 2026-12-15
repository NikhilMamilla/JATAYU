"""T-OFS-01..: the file-based `OriginalFileStore` (W3 Row 3d, R-HK-01).

Content-addressed per case; idempotent; atomic; never takes a file name; the case id and the key are
checked before any path is built; nothing is logged."""

from __future__ import annotations

import hashlib
import logging
import os
import stat
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from saakshya.contracts.ports import OriginalFileStore
from saakshya.store.original_files import (
    ENV_ROOT,
    FileOriginalStore,
    OriginalFileCorrupt,
    from_environment,
)

pytestmark = pytest.mark.unit

CASE = "SYN-CASE-OFS-0001"
OTHER = "SYN-CASE-OFS-0002"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def store(tmp_path: Path) -> FileOriginalStore:
    return FileOriginalStore(tmp_path / "originals")


def files_under(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*") if p.is_file())


def test_ofs_01_it_satisfies_the_contract_port(store: FileOriginalStore) -> None:
    port: OriginalFileStore = store  # mypy checks the shape
    assert port is store


def test_ofs_02_put_returns_the_sha256_and_get_returns_the_same_bytes(
    store: FileOriginalStore,
) -> None:
    data = b"%PDF-1.7 synthetic bytes"
    key = store.put_original(CASE, data)
    assert key == sha(data)
    assert store.get_original(CASE, key) == data


def test_ofs_03_the_same_bytes_twice_is_one_file_and_no_rewrite(
    store: FileOriginalStore, tmp_path: Path
) -> None:
    data = b"same bytes"
    store.put_original(CASE, data)
    (path,) = files_under(tmp_path / "originals")
    before = (path.stat().st_ino, path.stat().st_mtime_ns)
    assert store.put_original(CASE, data) == sha(data)
    assert files_under(tmp_path / "originals") == [path]
    assert (path.stat().st_ino, path.stat().st_mtime_ns) == before


def test_ofs_04_different_bytes_are_different_files(
    store: FileOriginalStore, tmp_path: Path
) -> None:
    a, b = store.put_original(CASE, b"one"), store.put_original(CASE, b"two")
    assert a != b
    assert len(files_under(tmp_path / "originals")) == 2


def test_ofs_05_a_case_never_sees_another_cases_file(store: FileOriginalStore) -> None:
    key = store.put_original(CASE, b"private to one case")
    with pytest.raises(KeyError):
        store.get_original(OTHER, key)


def test_ofs_06_an_absent_key_is_a_key_error(store: FileOriginalStore) -> None:
    with pytest.raises(KeyError):
        store.get_original(CASE, sha(b"never stored"))


@pytest.mark.parametrize(
    "key",
    [
        "",
        "abc",
        "A" * 64,
        "g" * 64,
        "../" + "a" * 61,
        "a" * 63 + "/",
        "a" * 65,
        "a" * 32 + "/" + "a" * 31,
    ],
)
def test_ofs_07_a_malformed_key_is_a_key_error_and_touches_nothing(
    store: FileOriginalStore, tmp_path: Path, key: str
) -> None:
    with pytest.raises(KeyError):
        store.get_original(CASE, key)
    assert not (tmp_path / "originals").exists()  # not even the root was created


@pytest.mark.parametrize(
    "case_id",
    ["", "..", "../x", "a/b", "/etc", "x" * 100, "ab", ".hidden-case", "case\x00id", "case id"],
)
def test_ofs_08_a_hostile_case_id_is_refused_before_any_path_is_built(
    store: FileOriginalStore, tmp_path: Path, case_id: str
) -> None:
    with pytest.raises(ValueError):
        store.put_original(case_id, b"x")
    with pytest.raises(ValueError):
        store.get_original(case_id, sha(b"x"))
    assert not (tmp_path / "originals").exists()
    assert not any(p for p in tmp_path.rglob("*") if p.is_file())


def test_ofs_09_a_crash_before_the_rename_leaves_no_file_and_no_temp_file(
    store: FileOriginalStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_args: object, **_kwargs: object) -> None:
        raise OSError("simulated crash")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        store.put_original(CASE, b"half written")
    assert files_under(tmp_path / "originals") == []
    monkeypatch.undo()
    assert store.get_original(CASE, store.put_original(CASE, b"half written")) == b"half written"


def test_ofs_10_a_file_changed_on_disk_is_detected_by_get(
    store: FileOriginalStore, tmp_path: Path
) -> None:
    key = store.put_original(CASE, b"original content")
    (path,) = files_under(tmp_path / "originals")
    path.write_bytes(b"ORIGINAL CONTENT")  # same length, different bytes
    with pytest.raises(OriginalFileCorrupt):
        store.get_original(CASE, key)


def test_ofs_11_put_repairs_a_file_of_the_wrong_size(
    store: FileOriginalStore, tmp_path: Path
) -> None:
    key = store.put_original(CASE, b"complete content")
    (path,) = files_under(tmp_path / "originals")
    path.write_bytes(b"trunc")
    assert store.put_original(CASE, b"complete content") == key
    assert store.get_original(CASE, key) == b"complete content"


def test_ofs_12_files_are_private_to_the_owner(store: FileOriginalStore, tmp_path: Path) -> None:
    store.put_original(CASE, b"x")
    (path,) = files_under(tmp_path / "originals")
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700


def test_ofs_13_a_case_directory_that_is_a_symlink_out_of_the_root_is_refused(
    store: FileOriginalStore, tmp_path: Path
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    root = tmp_path / "originals"
    root.mkdir()
    (root / CASE).symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError):
        store.put_original(CASE, b"must not land outside")
    assert list(outside.iterdir()) == []


def test_ofs_14_nothing_is_logged(
    store: FileOriginalStore, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        key = store.put_original(CASE, b"secret-looking content")
        store.get_original(CASE, key)
        with pytest.raises(KeyError):
            store.get_original(CASE, sha(b"absent"))
    assert caplog.records == []


def test_ofs_15_empty_bytes_are_stored_like_any_other(store: FileOriginalStore) -> None:
    key = store.put_original(CASE, b"")
    assert key == sha(b"")
    assert store.get_original(CASE, key) == b""


@settings(max_examples=40, deadline=None)
@given(data=st.binary(max_size=4096))
def test_ofs_16_any_bytes_round_trip(data: bytes) -> None:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        local = FileOriginalStore(Path(tmp) / "o")
        assert local.get_original(CASE, local.put_original(CASE, data)) == data


def test_ofs_17_the_root_comes_from_the_environment_and_must_be_absolute(tmp_path: Path) -> None:
    store = from_environment({ENV_ROOT: str(tmp_path / "o")})
    assert store.get_original(CASE, store.put_original(CASE, b"x")) == b"x"
    with pytest.raises(ValueError):
        from_environment({})
    with pytest.raises(ValueError):
        from_environment({ENV_ROOT: "  "})
    with pytest.raises(ValueError):
        from_environment({ENV_ROOT: "relative/dir"})


def test_ofs_18_the_root_is_created_on_first_put_not_on_construction(tmp_path: Path) -> None:
    root = tmp_path / "later"
    FileOriginalStore(root)
    assert not root.exists()


def test_ofs_19_a_traversal_key_does_not_reach_a_file_outside_the_root(
    store: FileOriginalStore, tmp_path: Path
) -> None:
    store.put_original(CASE, b"x")  # the case directory must exist for the escaped path to resolve
    key = (
        "../" + "a" * 61
    )  # would resolve to <tmp>/aaaa...a, outside the root, if it were not checked
    (tmp_path / ("a" * 61)).write_bytes(b"a file that must stay unreachable")
    with pytest.raises(KeyError):
        store.get_original(CASE, key)
