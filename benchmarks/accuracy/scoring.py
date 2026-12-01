"""benchmarks.accuracy.scoring: honest recall / precision / evidence scoring of seeded-fraud cases.

Owner: Sathwik
Status: IMPLEMENTED (Sun 6 Dec 2026). Design: docs/architecture/benchmarks/benchmark_design.md.
Plain dataclasses for now; after contracts v1.0 a thin adapter maps contract Findings/Metrics in.

Rules (design sections 2-5)
- Actual findings with the same code and the same set of cited transaction ids count once.
- Each expectation pairs with at most one actual finding of the same code (deterministic choice).
- TP: severity >= min_severity, evidence fraction >= the code's threshold, required ev kinds cited.
- Near miss: paired but failing a TP condition -> counts as FN (with a reason), not as FP.
- FP: an unpaired finding whose code is in expected_absent_codes, or an unpaired HIGH/CRITICAL.
- Unpaired LOW/MEDIUM findings outside the absent list are listed (unexpected) but not counted.
- A rate with a zero denominator is "n/a", never 0 % or 100 %.
- No float anywhere: rates are integer fractions; values are Decimal. No network, no clock.
Hold-out seeds 1000-1019 are refused unless ``allow_holdout=True`` (Nikhil only, Week 4).
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Final

SEVERITY_RANK: Final[Mapping[str, int]] = {
    "INFO": 0,
    "LOW": 1,
    "MEDIUM": 2,
    "HIGH": 3,
    "CRITICAL": 4,
}
EVIDENCE_CAP: Final = 60
FULL: Final = 10_000  # basis points
EVIDENCE_THRESHOLD_BP: Final[Mapping[str, int]] = {
    "CIRCULAR_TRADING": FULL,
    "ROUND_TRIPPING": FULL,
    "WINDOW_DRESSING": FULL,
    "REVERSAL_PATTERN": FULL,
    "RELATED_PARTY": FULL,
    "GST_BANK_MISMATCH": 5_000,
}
DEV_SEEDS: Final = tuple(range(1, 21))
HOLDOUT_SEEDS: Final = tuple(range(1000, 1020))


class ScoringInputError(ValueError):
    """Malformed labels or output (unknown severity, hold-out seed without permission...)."""


def select_seeds(
    requested: Iterable[int] | None = None, allow_holdout: bool = False
) -> tuple[int, ...]:
    """Seeds to run: the development seeds by default; hold-out seeds only with explicit permission."""
    seeds = tuple(sorted(set(DEV_SEEDS if requested is None else requested)))
    if not allow_holdout and any(s in HOLDOUT_SEEDS for s in seeds):
        raise ScoringInputError("hold-out seeds 1000-1019 are run by Nikhil only (allow_holdout)")
    return seeds


# ------------------------------------------------------------------------------ inputs


@dataclass(frozen=True, slots=True)
class ExpectedFinding:
    code: str
    min_severity: str
    must_cite_txn_ids: tuple[str, ...] = ()
    must_cite_ev_kinds: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class MetricRange:
    code: str
    min_value: Decimal
    max_value: Decimal
    period_label: str = ""


@dataclass(frozen=True, slots=True)
class CaseLabels:
    scenario_id: str
    seed: int
    expected_findings: tuple[ExpectedFinding, ...] = ()
    expected_absent_codes: tuple[str, ...] = ()
    expected_metric_ranges: tuple[MetricRange, ...] = ()
    synthetic: bool = True


@dataclass(frozen=True, slots=True)
class ActualFinding:
    finding_id: str
    code: str
    severity: str
    ev_ids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ActualMetric:
    code: str
    value: Decimal | None
    status: str
    period_label: str = ""


# ------------------------------------------------------------------------------ rates


@dataclass(frozen=True, slots=True)
class Rate:
    numerator: int
    denominator: int

    @property
    def tenths_of_percent(self) -> int | None:
        """Rate in 0.1 % units, rounded half-even with integer maths; None when n/a."""
        if self.denominator == 0:
            return None
        quotient, remainder = divmod(self.numerator * 1000, self.denominator)
        if 2 * remainder > self.denominator or (
            2 * remainder == self.denominator and quotient % 2 == 1
        ):
            quotient += 1
        return quotient

    def text(self) -> str:
        tenths = self.tenths_of_percent
        if tenths is None:
            return f"n/a ({self.numerator}/{self.denominator})"
        return f"{self.numerator}/{self.denominator} ({tenths // 10}.{tenths % 10} %)"


def _rank(severity: str) -> int:
    if severity not in SEVERITY_RANK:
        raise ScoringInputError(f"unknown severity {severity!r}")
    return SEVERITY_RANK[severity]


def _kind(ev_id: str) -> str:
    parts = ev_id.split(":")
    return parts[2] if len(parts) > 2 else ""


# ------------------------------------------------------------------------------ case scoring


@dataclass(frozen=True, slots=True)
class Miss:
    code: str
    reason: str
    """NOT_FOUND, WRONG_SEVERITY, PARTIAL_EVIDENCE or MISSING_EV_KIND."""
    finding_id: str | None
    evidence_bp: int


@dataclass(frozen=True, slots=True)
class MetricCheck:
    code: str
    period_label: str
    ok: bool
    reason: str
    """OK, MISSING, NOT_COMPUTED (inconclusive) or OUT_OF_RANGE."""
    value: Decimal | None
    min_value: Decimal
    max_value: Decimal


@dataclass(frozen=True, slots=True)
class CaseReport:
    scenario_id: str
    seed: int
    tp_codes: tuple[str, ...]
    misses: tuple[Miss, ...]
    false_positives: tuple[ActualFinding, ...]
    unexpected_low: tuple[ActualFinding, ...]
    duplicates_ignored: tuple[str, ...]
    evidence_cited: int
    evidence_required: int
    metric_checks: tuple[MetricCheck, ...]

    @property
    def tp(self) -> int:
        return len(self.tp_codes)

    @property
    def fn(self) -> int:
        return len(self.misses)

    @property
    def fp(self) -> int:
        return len(self.false_positives)


def _dedupe(findings: Iterable[ActualFinding]) -> tuple[list[ActualFinding], list[str]]:
    best: dict[tuple[str, frozenset[str]], ActualFinding] = {}
    ignored: list[str] = []
    for f in sorted(findings, key=lambda f: (-_rank(f.severity), f.finding_id)):
        txn_ids = frozenset(e for e in f.ev_ids if _kind(e) == "T")
        # Findings without transaction evidence (e.g. MISSING_FILING for two different periods)
        # are never treated as duplicates of each other.
        key = (f.code, txn_ids or frozenset({"finding:" + f.finding_id}))
        if key in best:
            ignored.append(f.finding_id)
        else:
            best[key] = f
    return sorted(best.values(), key=lambda f: f.finding_id), sorted(ignored)


def _evidence(expected: ExpectedFinding, finding: ActualFinding) -> tuple[int, int, int]:
    """(cited required ids, required ids counted, fraction in bp)."""
    must = set(expected.must_cite_txn_ids)
    if not must:
        return 0, 0, FULL
    required = min(len(must), EVIDENCE_CAP)
    cited = min(len(must & set(finding.ev_ids)), required)
    return cited, required, cited * FULL // required


def score_case(
    labels: CaseLabels,
    findings: Iterable[ActualFinding],
    metrics: Iterable[ActualMetric],
) -> CaseReport:
    """Score one case's actual findings and metrics against its labels."""
    actual, duplicates = _dedupe(findings)
    unpaired = {f.finding_id: f for f in actual}
    tp_codes: list[str] = []
    misses: list[Miss] = []
    cited_total = required_total = 0
    for expected in sorted(
        labels.expected_findings, key=lambda e: (e.code, tuple(sorted(e.must_cite_txn_ids)))
    ):
        min_rank = _rank(expected.min_severity)
        candidates = [f for f in unpaired.values() if f.code == expected.code]
        if not candidates:
            misses.append(Miss(expected.code, "NOT_FOUND", None, 0))
            required_total += min(len(set(expected.must_cite_txn_ids)), EVIDENCE_CAP)
            continue
        chosen = min(
            candidates,
            key=lambda f: (-_evidence(expected, f)[2], -_rank(f.severity), f.finding_id),
        )
        del unpaired[chosen.finding_id]
        cited, required, fraction = _evidence(expected, chosen)
        cited_total += cited
        required_total += required
        kinds = {_kind(e) for e in chosen.ev_ids}
        if _rank(chosen.severity) < min_rank:
            misses.append(Miss(expected.code, "WRONG_SEVERITY", chosen.finding_id, fraction))
        elif fraction < EVIDENCE_THRESHOLD_BP.get(expected.code, FULL):
            misses.append(Miss(expected.code, "PARTIAL_EVIDENCE", chosen.finding_id, fraction))
        elif not set(expected.must_cite_ev_kinds) <= kinds:
            misses.append(Miss(expected.code, "MISSING_EV_KIND", chosen.finding_id, fraction))
        else:
            tp_codes.append(expected.code)
    absent = set(labels.expected_absent_codes)
    leftovers = sorted(unpaired.values(), key=lambda f: f.finding_id)
    false_positives = tuple(
        f for f in leftovers if f.code in absent or _rank(f.severity) >= SEVERITY_RANK["HIGH"]
    )
    unexpected = tuple(f for f in leftovers if f not in false_positives)
    return CaseReport(
        scenario_id=labels.scenario_id,
        seed=labels.seed,
        tp_codes=tuple(sorted(tp_codes)),
        misses=tuple(sorted(misses, key=lambda m: (m.code, m.reason, m.finding_id or ""))),
        false_positives=false_positives,
        unexpected_low=unexpected,
        duplicates_ignored=tuple(duplicates),
        evidence_cited=cited_total,
        evidence_required=required_total,
        metric_checks=_check_metrics(labels.expected_metric_ranges, list(metrics)),
    )


def _check_metrics(
    ranges: Iterable[MetricRange], metrics: list[ActualMetric]
) -> tuple[MetricCheck, ...]:
    checks: list[MetricCheck] = []
    for rng in sorted(ranges, key=lambda r: (r.code, r.period_label)):
        found = [
            m
            for m in metrics
            if m.code == rng.code and (not rng.period_label or m.period_label == rng.period_label)
        ]
        if not found:
            checks.append(
                MetricCheck(
                    rng.code, rng.period_label, False, "MISSING", None, rng.min_value, rng.max_value
                )
            )
            continue
        for m in sorted(found, key=lambda m: m.period_label):
            if m.value is None or m.status == "INCONCLUSIVE":
                reason, ok = "NOT_COMPUTED", False
            elif rng.min_value <= m.value <= rng.max_value:
                reason, ok = "OK", True
            else:
                reason, ok = "OUT_OF_RANGE", False
            checks.append(
                MetricCheck(
                    rng.code, m.period_label, ok, reason, m.value, rng.min_value, rng.max_value
                )
            )
    return tuple(checks)


# ------------------------------------------------------------------------------ aggregation


@dataclass(frozen=True, slots=True)
class BenchReport:
    cases: tuple[CaseReport, ...]
    synthetic_only: bool
    per_code: Mapping[str, tuple[int, int, int]] = field(default_factory=dict)
    """code -> (TP, FN, FP)."""

    def _sum(self, attr: str) -> int:
        return sum(int(getattr(c, attr)) for c in self.cases)

    @property
    def recall(self) -> Rate:
        tp = self._sum("tp")
        return Rate(tp, tp + self._sum("fn"))

    @property
    def precision(self) -> Rate:
        tp = self._sum("tp")
        return Rate(tp, tp + self._sum("fp"))

    @property
    def evidence_recall(self) -> Rate:
        return Rate(self._sum("evidence_cited"), self._sum("evidence_required"))

    @property
    def metric_accuracy(self) -> Rate:
        checks = [m for c in self.cases for m in c.metric_checks]
        return Rate(sum(1 for m in checks if m.ok), len(checks))


def score(
    cases: Iterable[tuple[CaseLabels, Iterable[ActualFinding], Iterable[ActualMetric]]],
) -> BenchReport:
    """Score many cases; results are in (scenario, seed) order whatever the input order."""
    items = list(cases)
    reports = sorted(
        (score_case(labels, findings, metrics) for labels, findings, metrics in items),
        key=lambda r: (r.scenario_id, r.seed),
    )
    per_code: dict[str, list[int]] = {}
    for r in reports:
        for code in r.tp_codes:
            per_code.setdefault(code, [0, 0, 0])[0] += 1
        for miss in r.misses:
            per_code.setdefault(miss.code, [0, 0, 0])[1] += 1
        for fp in r.false_positives:
            per_code.setdefault(fp.code, [0, 0, 0])[2] += 1
    return BenchReport(
        cases=tuple(reports),
        synthetic_only=all(labels.synthetic for labels, _, _ in items),
        per_code={k: (v[0], v[1], v[2]) for k, v in sorted(per_code.items())},
    )


# ------------------------------------------------------------------------------ rendering


def to_dict(report: BenchReport) -> dict[str, object]:
    def rate(r: Rate) -> dict[str, object]:
        return {"numerator": r.numerator, "denominator": r.denominator, "text": r.text()}

    return {
        "data": "synthetic" if report.synthetic_only else "mixed",
        "recall": rate(report.recall),
        "precision": rate(report.precision),
        "evidence_recall": rate(report.evidence_recall),
        "metric_accuracy": rate(report.metric_accuracy),
        "per_code": {k: {"tp": v[0], "fn": v[1], "fp": v[2]} for k, v in report.per_code.items()},
        "cases": [
            {
                "scenario_id": c.scenario_id,
                "seed": c.seed,
                "tp": list(c.tp_codes),
                "misses": [
                    {
                        "code": m.code,
                        "reason": m.reason,
                        "finding_id": m.finding_id,
                        "evidence_bp": m.evidence_bp,
                    }
                    for m in c.misses
                ],
                "false_positives": [
                    {"finding_id": f.finding_id, "code": f.code, "severity": f.severity}
                    for f in c.false_positives
                ],
                "unexpected_low": [f.finding_id for f in c.unexpected_low],
                "duplicates_ignored": list(c.duplicates_ignored),
                "metric_checks": [
                    {
                        "code": m.code,
                        "period": m.period_label,
                        "result": m.reason,
                        "value": None if m.value is None else str(m.value),
                        "min": str(m.min_value),
                        "max": str(m.max_value),
                    }
                    for m in c.metric_checks
                ],
            }
            for c in report.cases
        ],
    }


def render_json(report: BenchReport) -> str:
    return json.dumps(to_dict(report), sort_keys=True, indent=2)


def render_markdown(report: BenchReport) -> str:
    lines = [
        "# Accuracy benchmark (SYNTHETIC data)"
        if report.synthetic_only
        else "# Accuracy benchmark",
        "",
        "| Measure | Result |",
        "|---|---|",
        f"| Recall | {report.recall.text()} |",
        f"| Precision | {report.precision.text()} |",
        f"| Evidence recall | {report.evidence_recall.text()} |",
        f"| Metrics within range | {report.metric_accuracy.text()} |",
        "",
        "## Per finding code",
        "| Code | TP | FN | FP |",
        "|---|---|---|---|",
        *(f"| {k} | {v[0]} | {v[1]} | {v[2]} |" for k, v in report.per_code.items()),
        "",
        "## Misses (always listed)",
    ]
    problems = 0
    for c in report.cases:
        for m in c.misses:
            problems += 1
            lines.append(
                f"- {c.scenario_id}/seed {c.seed}: FN {m.code} ({m.reason}, evidence {m.evidence_bp} bp)"
            )
        for f in c.false_positives:
            problems += 1
            lines.append(
                f"- {c.scenario_id}/seed {c.seed}: FP {f.code} {f.severity} ({f.finding_id})"
            )
        for chk in c.metric_checks:
            if not chk.ok:
                problems += 1
                lines.append(
                    f"- {c.scenario_id}/seed {c.seed}: metric {chk.code} {chk.reason} (value {chk.value}, range {chk.min_value}..{chk.max_value})"
                )
    if problems == 0:
        lines.append("- none")
    return "\n".join(lines) + "\n"
