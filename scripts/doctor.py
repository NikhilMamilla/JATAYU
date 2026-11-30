"""Print the toolchain fingerprint. `--check` exits non-zero if installed packages differ from pyproject pins.

Every member pastes the output of `make doctor` into their weekly report. The uv.lock hash must be
identical on all machines.
"""

from __future__ import annotations

import hashlib
import importlib.metadata as md
import os
import platform
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PIN = re.compile(r"^\s*([A-Za-z0-9_.\-]+)\s*==\s*([A-Za-z0-9_.\-+]+)\s*$")


def run(cmd: list[str]) -> str:
    exe = shutil.which(cmd[0])
    if exe is None:
        return "NOT FOUND"
    try:
        out = subprocess.run(
            [exe, *cmd[1:]], capture_output=True, text=True, timeout=20, check=False
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return f"ERROR: {type(exc).__name__}"
    if out.returncode != 0:
        return "n/a"
    text = (out.stdout or out.stderr).strip().splitlines()
    return text[0] if text else "NO OUTPUT"


def pins() -> dict[str, str]:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    specs = list(data["project"]["dependencies"])
    for group in data.get("dependency-groups", {}).values():
        specs.extend(s for s in group if isinstance(s, str))
    found: dict[str, str] = {}
    for spec in specs:
        match = PIN.match(spec)
        if match:
            found[match.group(1)] = match.group(2)
    return found


def main() -> int:
    check = "--check" in sys.argv
    lock = ROOT / "uv.lock"
    lock_hash = hashlib.sha256(lock.read_bytes()).hexdigest() if lock.exists() else "MISSING"
    print("== Saakshya toolchain doctor ==")
    print(f"in dev container : {os.environ.get('SAAKSHYA_IN_DEV_CONTAINER') == '1'}")
    print(f"python           : {platform.python_version()} ({platform.machine()})")
    print(f"uv               : {run(['uv', '--version'])}")
    print(f"tesseract        : {run(['tesseract', '--version'])}")
    print(f"git branch       : {run(['git', '-C', str(ROOT), 'branch', '--show-current'])}")
    print(f"uv.lock sha256   : {lock_hash}")
    bad: list[str] = []
    if platform.python_version_tuple()[:2] != ("3", "12"):
        bad.append(f"python {platform.python_version()} != 3.12.x")
    for name, want in sorted(pins().items()):
        try:
            have = md.version(name)
        except md.PackageNotFoundError:
            have = "NOT INSTALLED"
        status = "ok" if have == want else "MISMATCH"
        if status != "ok":
            bad.append(f"{name}: want {want}, have {have}")
        print(f"  {name:<28} {have:<16} {status}")
    if lock_hash == "MISSING":
        bad.append("uv.lock missing")
    if bad:
        print("\nPROBLEMS:")
        for line in bad:
            print(f"  - {line}")
        return 1 if check else 0
    print("\nALL PINNED PACKAGES MATCH")
    return 0


if __name__ == "__main__":
    sys.exit(main())
