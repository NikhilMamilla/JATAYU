"""Our own timeout wrapper for synchronous agent calls (D9 condition 3, ADR 0003): "timeouts
are ours, not the framework's" because LangGraph's per-node `timeout=` only bounds ASYNC nodes
(architecture.md line 25) and every agent in this build is a plain sync function.

Owner: Nikhil. Allowed imports: contracts, store, llm, kernel, ingestion, agents.

A synchronous Python callable cannot be cancelled mid-call: a timeout here means the result is
discarded and the call is abandoned, never that the running thread is stopped (D9 condition 3's
own wording: "result discarded, thread may still finish"). The thread is never joined after a
timeout, by design.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeoutError


class AgentTimeoutError(TimeoutError):
    """Raised when a sync call exceeds its budget. The underlying thread may still be running;
    its result, if any, is discarded (D9 condition 3)."""


def run_with_budget[T](fn: Callable[..., T], *args: object, max_wall_s: int, **kwargs: object) -> T:
    """Run `fn(*args, **kwargs)`, raising `AgentTimeoutError` if it does not return within
    `max_wall_s` seconds. `max_wall_s <= 0` means "no bound" (runs inline, no thread)."""
    if max_wall_s <= 0:
        return fn(*args, **kwargs)
    pool = ThreadPoolExecutor(max_workers=1)
    future = pool.submit(fn, *args, **kwargs)
    try:
        result = future.result(timeout=max_wall_s)
    except FutureTimeoutError as exc:
        raise AgentTimeoutError(f"call exceeded its {max_wall_s}s budget") from exc
    finally:
        pool.shutdown(wait=False)
    return result
