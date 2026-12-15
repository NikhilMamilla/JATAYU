"""Builders for policy YAML text used across tests/policy. Not a test module."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SHIPPED_POLICY = REPO_ROOT / "config" / "policy" / "lending_policy_v1.yaml"

TAIL = """
pricing: {A: 1100, B: 1300, C: 1500, D: 1800, E: 2200}
structuring:
  min_ticket_paise: 10000000
  rounding_unit_paise: 1000000
  max_scenarios: 3
  tenure_options_months: [12, 24, 36]
"""


def rule_yaml(
    rule_id: str,
    fact: str,
    operator: str,
    threshold: str | None = None,
    *,
    kind: str = "HARD",
    on_unknown: str | None = None,
    stage: str = "PRE_STRUCTURING",
    clause: str = "POL-1.1",
    extra: str = "",
) -> str:
    unknown = on_unknown or "FAIL"
    lines = [
        f"  - id: {rule_id}",
        "    version: 1",
        f"    kind: {kind}",
        "    description: test rule",
        f"    fact: {fact}",
        f"    operator: {operator}",
    ]
    if threshold is not None:
        lines.append(f"    threshold: {threshold}")
    lines += [
        f"    stage: {stage}",
        f"    on_unknown: {unknown}",
        "    severity_on_fail: HIGH",
        f"    clause_ref: {clause}",
        "    rationale: test rationale",
    ]
    if extra:
        lines.append(extra)
    return "\n".join(lines)


# Added automatically when a test rule reads SECTOR_CODE and the test gave no map of its own
# (a bundle with a SECTOR_CODE rule must carry a sector_map).
DEFAULT_SECTORS = """
sector_map:
  "10": FOOD
  "13": TEXTILES
  "2520": ARMS
sector_codes_without_nic: [CRYPTO]
"""


def policy_text(*rules: str, tail: str = TAIL, sectors: bool = True) -> str:
    body = "\n".join(rules)
    if sectors and "SECTOR_CODE" in body and "sector_map" not in tail:
        tail = tail + DEFAULT_SECTORS
    return f"synthetic: true\npolicy_id: TEST-POLICY\nversion: 1\nrules:\n{body}\n{tail}"
