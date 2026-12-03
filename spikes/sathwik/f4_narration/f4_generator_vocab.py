"""Spike F4 re-measure (3 Dec 2026): the kernel narration rules (unchanged, rules v1) on the
narrations the synthetic generator emits in its 4 scenarios, development seed 1, and only those.

Throwaway experiment, not retuned. All strings are SYNTHETIC.
Run from the repo root:
    docker compose -f docker/docker-compose.yml run --rm dev python spikes/sathwik/f4_narration/f4_generator_vocab.py

Labels: what each narration IS, by the generator's own construction (synthetic/generator/bank.py
``monthly_clean_txns`` and synthetic/scenarios/circular.py ``_cycle_leg``), written per narration
shape below. A narration of an unknown shape stops the run, so a new generator vocabulary is
labelled by hand before it is measured.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from f4_narration_rules import RULES  # noqa: E402
from synthetic.generator.cli import _BUILDERS  # noqa: E402

# narration prefix -> the rules it is a TRUE positive for (by what the transaction is)
SHAPES: dict[str, frozenset[str]] = {
    "NEFT CR SALES INV ": frozenset(),  # a customer's sales payment
    "NEFT DR SUPPLIER PAYMENT": frozenset(),  # a payment to a supplier
    "RTGS CR SYN-CYCLE ": frozenset(),  # a cycle leg received (fraud, not a rule class here)
    "RTGS DR SYN-CYCLE ": frozenset(),  # a cycle leg paid
}


def label(narration: str) -> frozenset[str]:
    for prefix, positives in SHAPES.items():
        if narration.startswith(prefix):
            return positives
    raise SystemExit(f"unlabelled narration shape: {narration!r}")


def main() -> None:
    rows = [
        (scenario, txn.narration)
        for scenario in sorted(_BUILDERS)
        for stmt in _BUILDERS[scenario](1)[0].bank_statements
        for txn in stmt.transactions
    ]
    distinct = sorted({n for _, n in rows})
    print(f"rows: {len(rows)}; distinct narrations: {len(distinct)}; shapes: {len(SHAPES)}")
    print(
        f"{'rule':15s} {'TP':>3s} {'FN':>3s} {'FP':>3s} {'TN':>3s}  (over rows)  precision  recall"
    )
    for name, rule in RULES.items():
        tp = sum(1 for _, n in rows if name in label(n) and rule(n))
        fn = sum(1 for _, n in rows if name in label(n) and not rule(n))
        fp = sum(1 for _, n in rows if name not in label(n) and rule(n))
        tn = len(rows) - tp - fn - fp
        prec = f"{tp}/{tp + fp}" if tp + fp else "n/a"
        rec = f"{tp}/{tp + fn}" if tp + fn else "n/a"
        print(f"{name:15s} {tp:3d} {fn:3d} {fp:3d} {tn:3d}               {prec:>9s}  {rec:>6s}")
    hits = [(name, n) for n in distinct for name, rule in RULES.items() if rule(n)]
    print("rule hits on distinct narrations:", hits if hits else "none")
    print("distinct narrations:")
    for n in distinct:
        print(f"  {n!r}")


if __name__ == "__main__":
    main()
