"""Sending one message to another agent (decision 99).

Owner: Nikhil. Allowed imports: contracts.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Final

from saakshya.contracts.agent_io import AgentContext, AgentError
from saakshya.contracts.messages import AgentMessage

ERROR_MESSAGE: Final = "MESSAGE_NOT_WRITTEN"


def say(
    ctx: AgentContext, build: Callable[[], AgentMessage | None]
) -> tuple[tuple[AgentMessage, ...], tuple[AgentError, ...]]:
    """Build one message and store it: ``(messages, errors)``. A message that can't be built or stored never fails
    the agent. It is reported as an error and left out of the messages, so nobody is asked to answer it."""
    try:
        message = build()
        if message is None:
            return (), ()
        ctx.out.write_message(message)
    except Exception as exc:  # the class name only: the text may hold input values
        return (), (AgentError(code=ERROR_MESSAGE, message=type(exc).__name__, retryable=True),)
    return (message,), ()
