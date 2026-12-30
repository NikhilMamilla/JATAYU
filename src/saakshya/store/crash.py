"""What the log may say about a crash. The default writes the message and every local variable, so the names, account
numbers or a password of a real case would end in the log. This keeps the type of the error and the places in the code."""

from __future__ import annotations

import traceback
from pathlib import Path


def crash(exc: BaseException) -> dict[str, str]:
    """Fields for a log line: `error_type`, and `where` with the innermost place last."""
    frames = traceback.extract_tb(exc.__traceback__)
    where = " > ".join(f"{Path(f.filename).name}:{f.lineno} {f.name}" for f in frames[-12:])
    return {"error_type": type(exc).__name__, "where": where}
