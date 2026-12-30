"""How fast the read pages answer with 1, 10, 25 and 50 users at the same time. Synthetic data only.

    PYTHONPATH=.:src SAAKSHYA_ORIGINALS_DIR=/abs/empty/folder python -m benchmarks.load.run data/load-test.db

It makes a NEW database (the path must not exist): the three demo cases, read by the real worker, 200 more cases
without papers, and 50 made-up officers. It starts one API process on it, signs every officer in, and lets each one
ask for one page after the other with no pause, each page a random one of `PAGES`. The sign-in is not measured.

The asking program and the API share one computer, so a real server with users elsewhere gives other numbers.
"""

from __future__ import annotations

import asyncio
import os
import platform
import random
import secrets
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import httpx

from saakshya.api.auth import PasswordHasher
from saakshya.contracts.enums import Role
from saakshya.store import db, lifecycle
from saakshya.store.clock import SystemClock

LEVELS: Final = (1, 10, 25, 50)
SECONDS: Final = 15
EXTRA_CASES: Final = 200
PORT: Final = 8011
BASE: Final = f"http://127.0.0.1:{PORT}"
PAGES: Final = (
    "/cases",
    "/cases/{id}",
    "/cases/{id}/review",
    "/cases/{id}/workflow",
    "/engine/desk",
)
Sample = tuple[str, float, int]  # page, seconds, HTTP status (0: no answer)


def say(line: str) -> None:
    sys.stdout.write(line + "\n")


def percentile(values: list[float], percent: int) -> float:
    """Nearest rank: the smallest value that at least `percent` % of the values do not exceed."""
    ordered = sorted(values)
    return ordered[max(0, -(-len(ordered) * percent // 100) - 1)]


def summary(samples: list[Sample], seconds: float) -> dict[str, float]:
    times = [s[1] * 1000 for s in samples]
    failed = sum(1 for s in samples if s[2] != 200)
    return {
        "requests": len(samples),
        "per_second": len(samples) / seconds,
        **{f"p{p}": percentile(times, p) for p in (50, 95, 99)},
        "failed": failed,
        "error_percent": 100 * failed / len(samples),
    }


def make_database(path: Path) -> tuple[list[tuple[str, str]], list[str]]:
    """The officers (name, password) and the ids of the cases that the agents finished."""
    subprocess.run(  # noqa: S603  (our own program, no outside input)
        [sys.executable, "spikes/rishith/seed_live_demo.py", str(path)],
        check=True,
        env={**os.environ, "SAAKSHYA_DB_PATH": str(path)},
        stdout=subprocess.DEVNULL,
    )
    conn, clock, hasher = db.connect_and_migrate(str(path)), SystemClock(), PasswordHasher(4)
    done = [
        r[0] for r in conn.execute("SELECT case_id FROM cases WHERE status = 'AWAITING_APPROVAL'")
    ]
    for n in range(EXTRA_CASES):
        lifecycle.create_case(
            conn,
            clock,
            applicant_name=f"Load Test {n:03}",
            created_by="load-test",
            synthetic=True,
            request_id=f"req-load-{n}",
        )
    officers, admin = [], None
    for n in range(max(LEVELS) + 1):
        # The first one is called admin1, so that the API finds its own demo admin and starts.
        name, password = f"load{n:02}" if admin else "admin1", secrets.token_urlsafe(12)
        user_id = lifecycle.create_user(
            conn,
            clock,
            username=name,
            role=Role.OFFICER if admin else Role.ADMIN,
            password_hash=hasher.hash(password).decode("ascii"),
            created_by=admin,
            request_id=f"req-user-{n}",
        )
        if admin is None:
            admin = user_id
        else:
            officers.append((name, password))
    conn.close()
    return officers, done


async def one_user(token: str, cases: list[str], until: float, seed: int) -> list[Sample]:
    """One officer: page after page, no pause."""
    pick, out = random.Random(seed), list[Sample]()  # noqa: S311  (picks a page, no secret)
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx.AsyncClient(base_url=f"{BASE}/api/v1", headers=headers, timeout=30) as client:
        while time.perf_counter() < until:
            page = pick.choice(PAGES)
            start = time.perf_counter()
            try:
                status = (await client.get(page.format(id=pick.choice(cases)))).status_code
            except httpx.HTTPError:
                status = 0
            out.append((page, time.perf_counter() - start, status))
    return out


async def measure(tokens: list[str], cases: list[str]) -> list[tuple[int, float, list[Sample]]]:
    results = []
    await one_user(tokens[0], cases, time.perf_counter() + 3, 0)  # warm up, not counted
    for users in LEVELS:
        start = time.perf_counter()
        found = await asyncio.gather(
            *(one_user(tokens[n], cases, start + SECONDS, n) for n in range(users))
        )
        results.append((users, time.perf_counter() - start, [s for one in found for s in one]))
    return results


def sign_in(officers: list[tuple[str, str]]) -> list[str]:
    tokens = []
    for name, password in officers:
        answer = httpx.post(
            f"{BASE}/api/v1/auth/login", json={"username": name, "password": password}, timeout=30
        )
        answer.raise_for_status()
        tokens.append(answer.json()["access_token"])
    return tokens


def machine() -> str:
    def first(path: str, word: str) -> str:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
        return next(line.split(":", 1)[1].strip() for line in lines if line.startswith(word))

    memory = int(first("/proc/meminfo", "MemTotal").split()[0]) / 1024 / 1024
    return (
        f"{first('/proc/cpuinfo', 'model name')}, {os.cpu_count()} threads, {memory:.1f} GB of memory for Linux, "
        f"{platform.system()} {platform.release()}, Python {platform.python_version()}"
    )


def main() -> int:
    path = Path(sys.argv[1])
    if path.exists():
        sys.stderr.write("STOP: this database exists already\n")
        return 2
    officers, cases = make_database(path)
    api = subprocess.Popen(  # noqa: S603  (our own program, no outside input)
        [
            sys.executable,
            "-m",
            "uvicorn",
            "saakshya.api.app:create_app",
            "--factory",
            "--port",
            str(PORT),
            "--no-access-log",
            "--log-level",
            "warning",
        ],
        env={
            **os.environ,
            "SAAKSHYA_ENV": "dev",
            "SAAKSHYA_SERVICES": "store",
            "SAAKSHYA_DB_PATH": str(path),
        },
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,  # in dev the API prints the passwords of its own demo users
    )
    try:
        for _ in range(120):
            if api.poll() is not None:
                sys.stderr.write("STOP: the API did not start\n")
                return 1
            try:
                if httpx.get(f"{BASE}/api/v1/ready").status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(1)
        results = asyncio.run(measure(sign_in(officers), cases))
    finally:
        api.terminate()
        api.wait(timeout=30)
    say(f"Run of {datetime.now(UTC):%d %B %Y, %H:%M} UTC, {SECONDS} s for each line.")
    say(f"Computer: {machine()}. One API process, SQLite, asked from the same computer.\n")
    say("| Users | Requests | Per second | p50 ms | p95 ms | p99 ms | Errors |")
    say("|---|---|---|---|---|---|---|")
    for users, seconds, samples in results:
        s = summary(samples, seconds)
        say(
            f"| {users} | {s['requests']} | {s['per_second']:.0f} | {s['p50']:.0f} | {s['p95']:.0f} | {s['p99']:.0f} "
            f"| {s['failed']} ({s['error_percent']:.1f}%) |"
        )
    say(
        f"\nEach page with {LEVELS[-1]} users:\n\n| Page | Requests | p50 ms | p95 ms |\n|---|---|---|---|"
    )
    for page in PAGES:
        times = [s[1] * 1000 for s in results[-1][2] if s[0] == page]
        say(
            f"| `{page}` | {len(times)} | {percentile(times, 50):.0f} | {percentile(times, 95):.0f} |"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
