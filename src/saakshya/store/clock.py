"""The store's own `Clock` implementation. Every store/lifecycle function takes a `Clock`
argument rather than reading `datetime.now()` itself (master.md 8.6, 13), so timestamps are
reproducible in tests via `FakeClock`-style doubles built from the same `contracts.ports.Clock`
protocol.

Owner: Nikhil. Allowed imports: contracts, stdlib only.
"""

from __future__ import annotations

from datetime import UTC, datetime

from saakshya.contracts.ports import Clock


class SystemClock(Clock):
    """The real clock, used by the API/worker processes. Never used directly inside a test."""

    def now(self) -> datetime:
        return datetime.now(UTC)
