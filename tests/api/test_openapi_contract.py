"""OpenAPI snapshot and wording checks (T-API). Any API change must update the snapshot on purpose.

Regenerate after a deliberate change:
    docker compose -f docker/docker-compose.yml run --rm -e SAAKSHYA_UPDATE_SNAPSHOTS=1 dev pytest tests/api
then review the diff of tests/api/snapshots/openapi.json before committing.

Run tests only inside the dev container (Python 3.12): on Python 3.13 the snapshot differs because the 422 reason
phrase changed ("Unprocessable Entity" became "Unprocessable Content"), so a host run gives a false failure.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from tests.api.helpers import ReadyServices, dev_settings

from saakshya.api.app import create_app

SNAPSHOT = Path(__file__).parent / "snapshots" / "openapi.json"
FORBIDDEN_WORDS = re.compile(r"disburs|payout|pay out|release funds|release_funds", re.IGNORECASE)


def _current_openapi() -> str:
    app = create_app(services=ReadyServices(), settings=dev_settings())
    return json.dumps(app.openapi(), indent=2, sort_keys=True, ensure_ascii=True) + "\n"


def test_t_api_26_openapi_matches_snapshot() -> None:
    current = _current_openapi()
    if os.environ.get("SAAKSHYA_UPDATE_SNAPSHOTS") == "1":
        SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
        SNAPSHOT.write_text(current, encoding="utf-8")
    assert SNAPSHOT.exists(), (
        "snapshot missing: run with SAAKSHYA_UPDATE_SNAPSHOTS=1 (see module docstring)"
    )
    assert current == SNAPSHOT.read_text(encoding="utf-8"), (
        "OpenAPI changed. If deliberate, regenerate the snapshot (see module docstring) and review the diff."
    )


def test_t_api_28_error_code_enum_matches_catalogue() -> None:
    from typing import get_args

    from saakshya.api.errors import API_ERRORS
    from saakshya.api.schemas import ErrorCode

    assert set(get_args(ErrorCode)) == set(API_ERRORS)


def test_t_api_27_no_disbursal_wording_in_openapi() -> None:
    match = FORBIDDEN_WORDS.search(_current_openapi())
    assert match is None, (
        f"forbidden wording in the API contract: {match.group(0) if match else ''}"
    )
