"""Diagnostic: measure per-subprocess cost inside the dev container.

Answers one question only: is the L4 iteration cost container startup, Python startup,
or importing langgraph? Prints timings; writes nothing to the repository.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def timed(label: str, argv: list[str], cwd: str | None = None) -> None:
    t = time.time()
    p = subprocess.run(argv, capture_output=True, text=True, cwd=cwd)
    print(f"{label:<28} {time.time() - t:6.2f}s  rc={p.returncode}", flush=True)


def main() -> int:
    print(f"sys.executable={sys.executable}")
    timed("python -c pass", [sys.executable, "-c", "pass"])
    timed("python -c import langgraph", [sys.executable, "-c", "import langgraph"])
    timed(
        "worker --help (bind mount)",
        [sys.executable, os.path.join(HERE, "_worker.py"), "--help"],
        cwd=HERE,
    )

    # same code copied to container-local /tmp
    local = "/tmp/spike_copy"
    os.makedirs(local, exist_ok=True)
    for name in os.listdir(HERE):
        if name.endswith(".py"):
            with (
                open(os.path.join(HERE, name), "rb") as src,
                open(os.path.join(local, name), "wb") as dst,
            ):
                dst.write(src.read())
    timed("worker --help (/tmp copy)", [sys.executable, "_worker.py", "--help"], cwd=local)
    timed("worker --help (/tmp, again)", [sys.executable, "_worker.py", "--help"], cwd=local)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
