"""A file-based `OriginalFileStore`: immutable, content-addressed storage of an uploaded file's bytes.

Contract: `contracts.ports.OriginalFileStore` (CCR-001 item 11). It never takes or returns a file name
or path. The key is the lowercase SHA-256 of the bytes, scoped by case, so the same bytes in two cases
are two files and a case can never read another case's file.

Layout: `<root>/<case_id>/<sha256[:2]>/<sha256>`. Directories are private to the owner (0700) and
files too (0600). A write goes to a temporary file in the same directory, is flushed to disk, then
renamed into place, so a crash leaves either no file or the whole file, never a part.

Checked before any path is built: the case id against the contract's id pattern, the key against 64
lowercase hex characters. A case directory that is a symbolic link out of the root is refused.
`get_original` hashes what it reads and raises `OriginalFileCorrupt` if the bytes no longer match the
key. Nothing is logged: there is no file name, no content and no hash in any message.

Owner: Hansika (adapter for a contract port, W3 Row 3d); `store/` is Nikhil's and reviews this as Tier 1.
Allowed imports: contracts and stdlib only.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import re
import secrets
from collections.abc import Mapping
from pathlib import Path

from saakshya.contracts.ids import CaseId

ENV_ROOT = "SAAKSHYA_ORIGINALS_DIR"
"""The environment variable the worker and the API read the root directory from."""

_CASE_ID = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._-]{2,63}$"
)  # the contract's id pattern, `contracts/ids.py`
_KEY = re.compile(r"^[0-9a-f]{64}$")
_DIR_MODE = 0o700
_FILE_MODE = 0o600


class OriginalFileCorrupt(Exception):
    """The file under a key no longer hashes to that key. Fail closed: the caller must not use it."""


class FileOriginalStore:
    def __init__(self, root: Path) -> None:
        self._root = root

    # -- port ---------------------------------------------------------------------------------
    def put_original(self, case_id: CaseId, data: bytes) -> str:
        """Store `data`; returns its SHA-256. Idempotent: an existing file of the same size is kept
        untouched (no rewrite); one of another size is replaced (repair)."""
        digest = hashlib.sha256(data).hexdigest()
        path = self._path(case_id, digest)
        with contextlib.suppress(FileNotFoundError):
            if path.stat().st_size == len(data):
                return digest
        self._make_dirs(path.parent)
        temp = path.parent / f".tmp-{secrets.token_hex(8)}"
        try:
            fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, _FILE_MODE)
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp, path)
        except BaseException:
            with contextlib.suppress(FileNotFoundError):
                temp.unlink()
            raise
        self._sync_dir(path.parent)
        return digest

    def get_original(self, case_id: CaseId, sha256: str) -> bytes:
        """The bytes stored under `sha256` for this case. `KeyError` if absent or if the key is not a
        lowercase SHA-256; `OriginalFileCorrupt` if the file no longer matches its key."""
        self._check_case(case_id)
        if not _KEY.fullmatch(sha256):
            raise KeyError("no such original")
        path = self._path(case_id, sha256)
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            raise KeyError("no such original") from None
        if hashlib.sha256(data).hexdigest() != sha256:
            raise OriginalFileCorrupt("the stored file does not match its key")
        return data

    # -- helpers ------------------------------------------------------------------------------
    @staticmethod
    def _check_case(case_id: str) -> None:
        if not _CASE_ID.fullmatch(case_id):
            raise ValueError("case_id is not a valid case id")

    def _path(self, case_id: str, digest: str) -> Path:
        self._check_case(case_id)
        path = self._root / case_id / digest[:2] / digest
        case_dir = self._root / case_id
        if case_dir.is_symlink() or (
            case_dir.exists() and not case_dir.resolve().is_relative_to(self._root.resolve())
        ):
            raise ValueError("the case directory is not inside the root")
        return path

    def _make_dirs(self, directory: Path) -> None:
        directory.mkdir(mode=_DIR_MODE, parents=True, exist_ok=True)
        for made in (directory, directory.parent):  # the shard and the case directory, not the root
            os.chmod(made, _DIR_MODE)  # mkdir's mode is cut by the umask; make it exact

    @staticmethod
    def _sync_dir(directory: Path) -> None:
        fd = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def from_environment(env: Mapping[str, str]) -> FileOriginalStore:
    """Build the store from `SAAKSHYA_ORIGINALS_DIR`. It must be set and absolute; a worker or an API
    that cannot say where the originals live must not start by guessing."""
    value = env.get(ENV_ROOT, "").strip()
    if not value:
        raise ValueError(f"{ENV_ROOT} is not set")
    root = Path(value)
    if not root.is_absolute():
        raise ValueError(f"{ENV_ROOT} must be an absolute path")
    return FileOriginalStore(root)
