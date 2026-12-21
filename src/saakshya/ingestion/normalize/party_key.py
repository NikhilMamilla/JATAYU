"""`PARTY_KEY_V1`: a printed counterparty name to the string that identifies it (CCR-001 item 5a).

`party_key_v1` is a pure function over a string: no I/O, no clock, no logging, it never raises, and
the same text always gives the same key. Applying it to its own output changes nothing.

Steps, in this order:

1. Keep the first `MAX_INPUT_CHARS` characters (the work stays bounded for any input).
2. Remove control and zero-width characters (Unicode categories Cc and Cf), except that a tab, new
   line or similar white space becomes a space.
3. Unicode NFKC, then upper case, then NFKC again (upper-casing can create a new composed form).
4. Collapse white space to single spaces and trim.
5. Strip channel prefixes at the start, one after another: `UPI`, `NEFT`, `IMPS`, `RTGS`, `ACH`,
   `NACH` or `ECS`, then `/` or `-`, so `UPI/NEFT-ARUNA` gives `ARUNA`. A prefix without its
   separator (`UPIARUNA`, `UPI ARUNA`) is part of the name and stays.
6. Strip trailing reference numbers: a run of 6 or more digits that is a whole word at the end of
   the text, with the separators before it (`ARUNA TRADERS 123456`, `ARUNA/9876543210`). Digits
   inside or stuck to a word (`ARUNA123456`), a shorter run, and a number in the middle all stay.

Digits are matched as `[0-9]`, never with the digit shorthand, which also matches digits of other
scripts. Full-width
digits become ASCII in step 3, so they count; digits of other scripts are not reference numbers.

`narration_norm` uses the same steps minus step 5 (CCR-001 decisions, N3). This module does not
build `narration_norm`.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Final

PARTY_KEY_VERSION: Final = "PARTY_KEY_V1"
MAX_INPUT_CHARS: Final = 512
"""The narration cap in the contracts; a longer input is cut here before anything else."""

_PREFIX = re.compile(r"^(?:UPI|NEFT|IMPS|RTGS|ACH|NACH|ECS)[/-] ?")
_REFERENCE = re.compile(r"(?:^|[ /#:._-]+)[0-9]{6,}$")


def _clean(text: str) -> str:
    kept = []
    for ch in text:
        category = unicodedata.category(ch)
        if category in ("Cc", "Cf"):
            kept.append(" " if ch.isspace() else "")
        else:
            kept.append(ch)
    return "".join(kept)


def party_key_v1(text: str) -> str:
    """The `PARTY_KEY_V1` key of `text`; an empty string when nothing is left."""
    work = _clean(text[:MAX_INPUT_CHARS])
    work = unicodedata.normalize("NFKC", unicodedata.normalize("NFKC", work).upper())
    work = " ".join(work.split())
    while match := _PREFIX.match(work):
        work = work[match.end() :]
    while match := _REFERENCE.search(work):
        work = work[: match.start()]
    return work.strip()
