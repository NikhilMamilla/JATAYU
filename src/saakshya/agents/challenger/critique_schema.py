"""The `ChallengerCritique` output schema of Challenger layer 2 (hardening item 20, W3-SK-01b).

Owner: Saket. Allowed imports: standard library, pydantic, this package. Status: IMPLEMENTED.

It checks the shape only: `{"items": [{code, severity, ev_ids, text}, ...]}`, nothing else, no
unknown field at either level, frozen. What each item may say (the one allowed code, evidence ids
that were shown, text checks, severity cap) is still decided per item in `critique.py`, so one bad
item drops itself and not the whole round.

`CRITIQUE_SCHEMAS` is the mapping an engine takes (`OllamaClient(registry, config, schemas)`);
the composition root passes it in when it gives the Challenger a model. Nothing here turns the
critique on: layer 2 stays off by default.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final

from pydantic import BaseModel, ConfigDict

from saakshya.agents.challenger.critique import SCHEMA_NAME


class CritiqueItem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str
    severity: str
    ev_ids: list[str]
    text: str


class ChallengerCritique(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    items: list[CritiqueItem]


CRITIQUE_SCHEMAS: Final[Mapping[str, type[BaseModel]]] = {SCHEMA_NAME: ChallengerCritique}
