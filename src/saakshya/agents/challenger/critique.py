"""Challenger layer 2: the optional model critique (W3-SK-01, design section 4).

Owner: Saket. Allowed imports: standard library, contracts, this package. Status: IMPLEMENTED.

The model is advisory only. It sees codes, severities, statuses and evidence ids, never document
text and never a finding's free-text summary. Whatever it returns is filtered here, by code:

- an item is dropped unless its code is exactly `ADVISORY_CODE` (every other code, registered or
  not, is refused: an allowlist of one), severity and evidence ids are well formed and every
  evidence id is one that was shown to the model;
- severity is capped at MEDIUM; origin LLM, blocker class OVERRIDABLE and basis INFERRED are
  forced (the `Objection` contract refuses anything else); an LLM objection never blocks approval;
- the text is kept only if it passes the checks below (no digit or number word, no money or
  percent word, no decision word, no markup, ASCII only, 300 characters at most); otherwise it
  is replaced by a template built from the code, and if the template fails too the item is dropped;
- an item is dropped when the checklist already raised the same code on the same evidence, or
  when the model repeated itself; at most `MAX_LLM_OBJECTIONS` are kept.

Nothing the model returns reaches a policy fact, a grade, an amount or the approval gate. When the
model is missing, fails, falls back or returns something unusable, there are no model objections
and the checklist stands alone.

The text checks mirror the CAM verifier's (agents may not import each other, so the word lists are
copied; `test_t_chl_53` fails if the CAM lexicon grows a word this copy lacks).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from pydantic import BaseModel, ConfigDict

from saakshya.agents.challenger.contract_adapter import objection_id
from saakshya.contracts.enums import (
    AgentName,
    BlockerClass,
    FactBasis,
    ObjectionStatus,
    Severity,
)
from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import CaseId
from saakshya.contracts.llm import LLMRequest, LLMStatus, ModelTier
from saakshya.contracts.metrics import Metric
from saakshya.contracts.objections import Objection
from saakshya.contracts.policy import PolicyResult
from saakshya.contracts.ports import LLMPort

ADVISORY_CODE: Final = "LLM_ADVISORY"
"""The one objection code a model item may carry. Any other code, registered or not, is refused
(an allowlist of one, hardening item 21). It is not a checklist code and not in `OBJECTION_CODES`."""
PROMPT_ID: Final = "challenger_critique"
PROMPT_VERSION: Final = 1
SCHEMA_NAME: Final = "ChallengerCritique"
MAX_TOKENS: Final = 800


class CritiqueItem(BaseModel):
    """One item of the model's JSON answer, as plain text fields. What the fields may hold is
    decided later, item by item, in `_as_item` (code allowlist, evidence ids, severity cap)."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    code: str
    severity: str
    ev_ids: list[str]
    text: str


class ChallengerCritique(BaseModel):
    """The shape of the model's whole answer (`challenger_critique` prompt, schema_name). Frozen,
    and unknown fields are refused at both levels, so a reply with an extra field is unusable as a
    whole and the critique falls back to the checklist alone."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    items: list[CritiqueItem]


SCHEMAS: Final[Mapping[str, type[BaseModel]]] = {SCHEMA_NAME: ChallengerCritique}
"""What the engine is given as its `schemas` argument for this prompt."""
MAX_LLM_OBJECTIONS: Final = 5
MAX_ITEMS_READ: Final = 20
MAX_EV_PER_ITEM: Final = 20
MAX_CLAIM_LINES: Final = 200
MAX_TEXT_CHARS: Final = 300

STATUS_OK: Final = "OK"
STATUS_UNAVAILABLE: Final = "UNAVAILABLE"
STATUS_NO_CLAIMS: Final = "NO_CLAIMS"

_WORD_RE: Final = re.compile(r"[a-z]+")
_ALLOWED_PUNCTUATION: Final = frozenset(" .,;:'\"()-/&!?")
_SEVERITY_CAP: Final = {
    "CRITICAL": Severity.MEDIUM,
    "HIGH": Severity.MEDIUM,
    "MEDIUM": Severity.MEDIUM,
    "LOW": Severity.LOW,
    "INFO": Severity.INFO,
}

NUMBER_WORDS: Final[frozenset[str]] = frozenset(
    {
        "billion", "billions", "crore", "crores", "double", "dozen", "dozens", "eight",
        "eighteen", "eighteenth", "eighth", "eightieth", "eighty", "eleven", "eleventh",
        "fifteen", "fifteenth", "fifth", "fiftieth", "fifty", "first", "five", "fortieth",
        "forty", "four", "fourteen", "fourteenth", "fourth", "half", "hundred", "hundreds",
        "hundredth", "lakh", "lakhs", "million", "millions", "nine", "nineteen", "nineteenth",
        "ninetieth", "ninety", "ninth", "once", "one", "quarter", "quarters", "second", "seven",
        "seventeen", "seventeenth", "seventh", "seventieth", "seventy", "six", "sixteen",
        "sixteenth", "sixth", "sixtieth", "sixty", "ten", "tens", "tenth", "third", "thirteen",
        "thirteenth", "thirtieth", "thirty", "thousand", "thousands", "thousandth", "three",
        "thrice", "trillion", "triple", "twelfth", "twelve", "twentieth", "twenty", "twice",
        "two", "zero",
    }
)  # fmt: skip
CURRENCY_WORDS: Final[frozenset[str]] = frozenset(
    {"dollar", "dollars", "eur", "gbp", "inr", "paisa", "paise", "rs", "rupee", "rupees", "usd"}
)
PERCENT_WORDS: Final[frozenset[str]] = frozenset(
    {"bp", "bps", "pct", "percent", "percentage", "percentages", "permille"}
)
DECISION_STEMS: Final[tuple[str, ...]] = ("approv", "sanction", "disburs", "reject", "declin")
_LINK_WORDS: Final[frozenset[str]] = frozenset({"http", "https", "www", "javascript", "mailto"})


def text_is_clean(text: object) -> bool:
    """True if `text` may be shown as an objection summary."""
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT_CHARS:
        return False
    if not all(
        ch.isascii() and ((ch.isalpha()) or ch in _ALLOWED_PUNCTUATION) for ch in text
    ):  # digits, newlines, markup, symbols and other scripts all fail here
        return False
    words = _WORD_RE.findall(text.casefold())
    if set(words) & (NUMBER_WORDS | CURRENCY_WORDS | PERCENT_WORDS | _LINK_WORDS):
        return False
    return not any(w.startswith(DECISION_STEMS) for w in words)


def template_text() -> str:
    """The summary used when the model's own text fails the checks."""
    return "A model-assisted review flagged a point for an officer to check."


@dataclass(frozen=True)
class Claims:
    """What the model is shown: `text` (codes and ids only), the evidence ids it may cite, and
    which agent produced the first claim citing each id (used as the objection's owner)."""

    text: str
    allowed_ev_ids: frozenset[str]
    ev_owner: Mapping[str, AgentName]


def build_claims(
    *,
    findings: Iterable[Finding],
    metrics: Iterable[Metric],
    policy_results: Iterable[PolicyResult],
    objections: Iterable[Objection],
) -> Claims:
    """One line per claim, sorted, so the same facts give the same text in any input order.
    Free text (summaries, shown values, params) is deliberately left out."""
    lines: list[tuple[str, tuple[str, ...], AgentName]] = []
    for f in findings:
        lines.append(
            (
                f"FINDING {f.code} severity={f.severity.value} basis={f.basis.value}"
                f" agent={f.agent.value}",
                tuple(f.ev_ids),
                f.agent,
            )
        )
    for m in metrics:
        lines.append(
            (
                f"METRIC {m.code} status={m.status.value} agent={m.agent.value}",
                m.input_ev_ids,
                m.agent,
            )
        )
    for r in policy_results:
        lines.append(
            (
                f"POLICY {r.rule_id} outcome={r.outcome} kind={r.kind.value}",
                tuple(r.input_ev_ids),
                AgentName.POLICY,
            )
        )
    for o in objections:
        lines.append(
            (
                f"OBJECTION {o.code} severity={o.severity.value} blocker={o.blocker_class.value}",
                tuple(o.ev_ids),
                o.owner_agent,
            )
        )
    rendered = sorted(
        (f"{head} ev={','.join(sorted(set(evs))) or '-'}", evs, agent) for head, evs, agent in lines
    )[:MAX_CLAIM_LINES]
    owner: dict[str, AgentName] = {}
    for _line, evs, agent in rendered:
        for ev in evs:
            owner.setdefault(ev, agent)
    return Claims(
        text="\n".join(line for line, _e, _a in rendered),
        allowed_ev_ids=frozenset(owner),
        ev_owner=owner,
    )


@dataclass(frozen=True)
class CritiqueOutcome:
    objections: tuple[Objection, ...] = ()
    status: str = STATUS_OK
    dropped: int = 0
    replaced: int = 0


def _as_item(
    raw: object, allowed: frozenset[str]
) -> tuple[str, Severity, tuple[str, ...], object] | None:
    if not isinstance(raw, dict):
        return None
    code, severity, ev_raw = raw.get("code"), raw.get("severity"), raw.get("ev_ids")
    if code != ADVISORY_CODE:  # allowlist of one: every other code is refused
        return None
    if not isinstance(severity, str) or severity not in _SEVERITY_CAP:
        return None
    if not isinstance(ev_raw, list) or not ev_raw or len(ev_raw) > MAX_EV_PER_ITEM:
        return None
    if not all(isinstance(e, str) and e in allowed for e in ev_raw):
        return None
    return code, _SEVERITY_CAP[severity], tuple(dict.fromkeys(ev_raw)), raw.get("text")


def critique_objections(
    llm: LLMPort,
    *,
    case_id: CaseId,
    run_no: int,
    claims_block: str,
    allowed_ev_ids: Iterable[str],
    ev_owner: Mapping[str, AgentName],
    checklist: Sequence[Objection],
) -> CritiqueOutcome:
    """Ask the model once and filter the answer. Never raises."""
    allowed = frozenset(allowed_ev_ids)
    try:
        result = llm.generate_structured(
            LLMRequest(
                prompt_id=PROMPT_ID,
                prompt_version=PROMPT_VERSION,
                variables={"claims_block": claims_block},
                tier=ModelTier.LARGE,
                schema_name=SCHEMA_NAME,
                max_tokens=MAX_TOKENS,
            )
        )
    except Exception:  # a broken model must never break the Challenger
        return CritiqueOutcome(status=STATUS_UNAVAILABLE)
    items = result.parsed_json.get("items") if result.parsed_json is not None else None
    if result.status is not LLMStatus.OK or not isinstance(items, list):
        return CritiqueOutcome(status=STATUS_UNAVAILABLE)

    seen = {(o.code, frozenset(o.ev_ids)) for o in checklist}
    kept: list[Objection] = []
    dropped = replaced = 0
    for raw in items[:MAX_ITEMS_READ]:
        if len(kept) >= MAX_LLM_OBJECTIONS:
            break
        item = _as_item(raw, allowed)
        if item is None:
            dropped += 1
            continue
        code, severity, ev_ids, text = item
        key = (code, frozenset(ev_ids))
        if key in seen:
            dropped += 1
            continue
        summary = text if text_is_clean(text) else template_text()
        if summary is not text:
            replaced += 1
        if not text_is_clean(summary):
            dropped += 1
            replaced -= 1
            continue
        seen.add(key)
        kept.append(
            Objection(
                # severity is part of the id: a model that rates the same point differently in
                # round 2 gets a new id instead of a material-field conflict in the store
                objection_id=objection_id(
                    case_id, run_no, code, ev_ids, "PRE_CAM", f"LLM:{severity.value}"
                ),
                code=code,
                severity=severity,
                blocker_class=BlockerClass.OVERRIDABLE,
                owner_agent=ev_owner.get(ev_ids[0], AgentName.CHALLENGER),
                raised_by=AgentName.CHALLENGER,
                basis=FactBasis.INFERRED,
                origin="LLM",
                phase="PRE_CAM",
                summary=str(summary),
                status=ObjectionStatus.OPEN,
                ev_ids=ev_ids,
            )
        )
    return CritiqueOutcome(tuple(kept), STATUS_OK, dropped, replaced)


def run_critique(
    llm: LLMPort,
    *,
    case_id: CaseId,
    run_no: int,
    findings: Iterable[Finding],
    metrics: Iterable[Metric],
    policy_results: Iterable[PolicyResult],
    checklist: Sequence[Objection],
) -> CritiqueOutcome:
    """Build the claims block from the case and run the critique. No claims, no model call."""
    claims = build_claims(
        findings=findings, metrics=metrics, policy_results=policy_results, objections=checklist
    )
    if not claims.text:
        return CritiqueOutcome(status=STATUS_NO_CLAIMS)
    return critique_objections(
        llm,
        case_id=case_id,
        run_no=run_no,
        claims_block=claims.text,
        allowed_ev_ids=claims.allowed_ev_ids,
        ev_owner=claims.ev_owner,
        checklist=checklist,
    )
