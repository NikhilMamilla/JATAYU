"""Spike F3 re-measure (3 Dec 2026): the same matcher (v2 canonical names, score_bp) on the names
the synthetic generator emits in its 4 scenarios, development seed 1, and only those.

Throwaway experiment, not retuned. All names are SYNTHETIC.
Run from the repo root:
    docker compose -f docker/docker-compose.yml run --rm dev python spikes/sathwik/f3_party_match/f3_generator_names.py

Strings collected per case, each with its ground-truth party taken from the generator itself:
- applicant name fields of KycPack, UdyamRecord, BureauReport, LoanApplication -> the APPLICANT
  statement's ``account_holder_key``;
- the kind-P evidence excerpt of each bank statement ("Bank statement for <name>", the prefix
  removed) -> that statement's ``account_holder_key``;
- each statement's ``account_holder_key`` and each row's ``counterparty_raw`` -> the row's
  ``party_key``.
Pairs: every two DIFFERENT strings within one case (party matching never crosses cases).
"""

from __future__ import annotations

import sys
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from f3_party_match import canonical_v2, score_bp  # noqa: E402
from synthetic.generator.cli import _BUILDERS  # noqa: E402

POSSIBLE_BP = 8500  # recon.party_possible_score_bp
P_PREFIX = "Bank statement for "


def case_strings(scenario: str) -> dict[str, str]:
    """name string -> ground-truth party key, for one generated case."""
    bundle, _ = _BUILDERS[scenario](1)
    out: dict[str, str] = {}
    applicant = next(s for s in bundle.bank_statements if s.holder_role == "APPLICANT")
    for family in (bundle.kyc_packs, bundle.udyam_records, bundle.bureau_reports):
        for model in family:
            out[model.name] = applicant.account_holder_key
    for app in bundle.loan_applications:
        if app.applicant_name:
            out[app.applicant_name] = applicant.account_holder_key
    holder_of = {s.doc_ev_id: s.account_holder_key for s in bundle.bank_statements}
    for ev in bundle.evidence:
        if ev.ev_id in holder_of and ev.text_excerpt.startswith(P_PREFIX):
            out[ev.text_excerpt.removeprefix(P_PREFIX)] = holder_of[ev.ev_id]
    for stmt in bundle.bank_statements:
        out[stmt.account_holder_key] = stmt.account_holder_key
        for txn in stmt.transactions:
            if txn.counterparty_raw is not None and txn.party_key is not None:
                out[txn.counterparty_raw] = txn.party_key
    return out


def main() -> None:
    rows = []
    for scenario in sorted(_BUILDERS):
        strings = case_strings(scenario)
        for (a, pa), (b, pb) in combinations(sorted(strings.items()), 2):
            rows.append((scenario, a, b, pa == pb, score_bp(a, b, canonical_v2)))
    same = [r for r in rows if r[3]]
    diff = [r for r in rows if not r[3]]
    print(f"pairs: {len(rows)} ({len(same)} same party, {len(diff)} different)")
    for name, hit in (
        (
            "EXACT (identical v2 canonical names)",
            lambda r: canonical_v2(r[1]) == canonical_v2(r[2]),
        ),
        (f"POSSIBLE (score >= {POSSIBLE_BP})", lambda r: r[4] >= POSSIBLE_BP),
    ):
        tp = sum(1 for r in same if hit(r))
        fp = sum(1 for r in diff if hit(r))
        fn = len(same) - tp
        prec = f"{tp * 1000 // (tp + fp) / 10:.1f} %" if tp + fp else "n/a (nothing matched)"
        rec = f"{tp * 1000 // (tp + fn) / 10:.1f} %" if same else "n/a"
        print(f"{name}: TP {tp} FP {fp} FN {fn} precision {prec} recall {rec}")
    print("\nall pairs (scenario, score, same party?, a, b):")
    for scenario, a, b, is_same, score in sorted(rows, key=lambda r: (r[0], -r[4])):
        print(f"  {scenario:26s} {score:5d} {'SAME' if is_same else 'diff'}  {a!r} vs {b!r}")


if __name__ == "__main__":
    main()
