"""The file outside the repository that holds the mail account and the online model (`SAAKSHYA_SECRETS_FILE`).
Only its owner may read it. Nothing here logs or repeats a value."""

from __future__ import annotations

import os
import stat
from typing import Literal

Problem = Literal["NOT_SET_UP", "FILE_OPEN"]


def read_secrets(path: str | None) -> dict[str, str] | Problem:
    """Read again for each use, so a corrected file works at once."""
    if not path:
        return "NOT_SET_UP"
    try:
        with open(path, encoding="utf-8") as file:
            if stat.S_IMODE(os.fstat(file.fileno()).st_mode) & 0o077:
                return "FILE_OPEN"
            lines = file.read().splitlines()
    except (OSError, UnicodeDecodeError):
        return "NOT_SET_UP"
    pairs = (line.partition("=") for line in lines if not line.lstrip().startswith("#"))
    return {k.strip(): v.strip().strip("\"'") for k, _, v in pairs}
