"""Spike R4: run 12 hand-made SYNTHETIC applicant profiles through config/scoring/scorecard_v1.yaml.

Throwaway experiment (never imported by src). Run inside the dev container:
    docker compose -f docker/docker-compose.yml run --rm -T dev python spikes/rishith/r4_scorecard_sanity.py
Prints score, grade and the expectation for each profile; the verdict is in docs/architecture/api/spike_verdicts.md.
"""

from __future__ import annotations

from collections import Counter
from decimal import Decimal
from pathlib import Path

from saakshya.kernel.scoring import Fact, load_scorecard_from_text, score

D = Decimal
BASE_CLEAN = {"FRAUD_CRITICAL_COUNT": 0, "FRAUD_HIGH_COUNT": 0, "KYC_MATCH": 1}

PROFILES: list[tuple[str, str, dict[str, int | Decimal]]] = [
    (
        "P01 strong, established",
        "A",
        {
            "BUREAU_HISTORY_MONTHS": 96,
            "BUREAU_SCORE": 785,
            "BUREAU_DPD30_12M": 0,
            "BUREAU_DPD90_24M": 0,
            "BUREAU_UTILISATION_BP": 1800,
            "BUREAU_ENQUIRIES_6M": 1,
            "VINTAGE_MONTHS": 110,
            "ABB": 260_000_000,
            "BOUNCE_COUNT": 0,
            "CASH_DEPOSIT_SHARE": 800,
            "DSCR": D("1.85"),
            "BANK_TO_GST_RATIO": D("1.02"),
        },
    ),
    (
        "P02 good, one late payment",
        "B",
        {
            "BUREAU_HISTORY_MONTHS": 60,
            "BUREAU_SCORE": 725,
            "BUREAU_DPD30_12M": 1,
            "BUREAU_DPD90_24M": 0,
            "BUREAU_UTILISATION_BP": 4200,
            "BUREAU_ENQUIRIES_6M": 2,
            "VINTAGE_MONTHS": 48,
            "ABB": 90_000_000,
            "BOUNCE_COUNT": 1,
            "CASH_DEPOSIT_SHARE": 1500,
            "DSCR": D("1.40"),
            "BANK_TO_GST_RATIO": D("0.92"),
        },
    ),
    (
        "P03 average trader",
        "C",
        {
            "BUREAU_HISTORY_MONTHS": 40,
            "BUREAU_SCORE": 690,
            "BUREAU_DPD30_12M": 1,
            "BUREAU_DPD90_24M": 0,
            "BUREAU_UTILISATION_BP": 6500,
            "BUREAU_ENQUIRIES_6M": 4,
            "VINTAGE_MONTHS": 30,
            "ABB": 30_000_000,
            "BOUNCE_COUNT": 2,
            "CASH_DEPOSIT_SHARE": 3000,
            "DSCR": D("1.20"),
            "BANK_TO_GST_RATIO": D("0.80"),
        },
    ),
    (
        "P04 weak, stressed",
        "D",
        {
            "BUREAU_HISTORY_MONTHS": 30,
            "BUREAU_SCORE": 640,
            "BUREAU_DPD30_12M": 2,
            "BUREAU_DPD90_24M": 0,
            "BUREAU_UTILISATION_BP": 8000,
            "BUREAU_ENQUIRIES_6M": 5,
            "VINTAGE_MONTHS": 26,
            "ABB": 15_000_000,
            "BOUNCE_COUNT": 3,
            "CASH_DEPOSIT_SHARE": 4500,
            "DSCR": D("1.05"),
            "BANK_TO_GST_RATIO": D("0.75"),
        },
    ),
    (
        "P05 very weak, past default",
        "E",
        {
            "BUREAU_HISTORY_MONTHS": 50,
            "BUREAU_SCORE": 560,
            "BUREAU_DPD30_12M": 5,
            "BUREAU_DPD90_24M": 2,
            "BUREAU_UTILISATION_BP": 9600,
            "BUREAU_ENQUIRIES_6M": 8,
            "VINTAGE_MONTHS": 20,
            "ABB": 4_000_000,
            "BOUNCE_COUNT": 7,
            "CASH_DEPOSIT_SHARE": 6500,
            "DSCR": D("0.80"),
            "BANK_TO_GST_RATIO": D("0.55"),
        },
    ),
    (
        "P06 thin-file, strong cash flow",
        "B (capped)",
        {
            "VINTAGE_MONTHS": 70,
            "ABB": 220_000_000,
            "BOUNCE_COUNT": 0,
            "CASH_DEPOSIT_SHARE": 900,
            "MONTHS_COVERED": 12,
            "DSCR": D("1.60"),
            "BANK_TO_GST_RATIO": D("1.00"),
        },
    ),
    (
        "P07 thin-file, average",
        "C",
        {
            "BUREAU_HISTORY_MONTHS": 3,
            "VINTAGE_MONTHS": 24,
            "ABB": 40_000_000,
            "BOUNCE_COUNT": 1,
            "CASH_DEPOSIT_SHARE": 2500,
            "MONTHS_COVERED": 12,
            "DSCR": D("1.30"),
            "BANK_TO_GST_RATIO": D("0.88"),
        },
    ),
    (
        "P08 thin-file, new and weak",
        "E",
        {
            "VINTAGE_MONTHS": 8,
            "ABB": 6_000_000,
            "BOUNCE_COUNT": 4,
            "CASH_DEPOSIT_SHARE": 5500,
            "MONTHS_COVERED": 6,
            "DSCR": D("0.95"),
            "BANK_TO_GST_RATIO": D("0.65"),
        },
    ),
    (
        "P09 strong but CRITICAL fraud (circular trading)",
        "E (knock-out)",
        {
            "BUREAU_HISTORY_MONTHS": 96,
            "BUREAU_SCORE": 780,
            "BUREAU_DPD30_12M": 0,
            "BUREAU_DPD90_24M": 0,
            "BUREAU_UTILISATION_BP": 2000,
            "BUREAU_ENQUIRIES_6M": 1,
            "VINTAGE_MONTHS": 90,
            "ABB": 250_000_000,
            "BOUNCE_COUNT": 0,
            "CASH_DEPOSIT_SHARE": 700,
            "DSCR": D("1.70"),
            "BANK_TO_GST_RATIO": D("1.38"),
            "FRAUD_CRITICAL_COUNT": 1,
        },
    ),
    (
        "P10 good with one HIGH fraud finding",
        "D (knock-out)",
        {
            "BUREAU_HISTORY_MONTHS": 60,
            "BUREAU_SCORE": 740,
            "BUREAU_DPD30_12M": 0,
            "BUREAU_DPD90_24M": 0,
            "BUREAU_UTILISATION_BP": 3500,
            "BUREAU_ENQUIRIES_6M": 2,
            "VINTAGE_MONTHS": 50,
            "ABB": 80_000_000,
            "BOUNCE_COUNT": 1,
            "CASH_DEPOSIT_SHARE": 1800,
            "DSCR": D("1.45"),
            "BANK_TO_GST_RATIO": D("1.10"),
            "FRAUD_HIGH_COUNT": 1,
        },
    ),
    (
        "P11 strong but KYC mismatch",
        "E (knock-out)",
        {
            "BUREAU_HISTORY_MONTHS": 80,
            "BUREAU_SCORE": 770,
            "BUREAU_DPD30_12M": 0,
            "BUREAU_DPD90_24M": 0,
            "BUREAU_UTILISATION_BP": 2200,
            "BUREAU_ENQUIRIES_6M": 0,
            "VINTAGE_MONTHS": 75,
            "ABB": 150_000_000,
            "BOUNCE_COUNT": 0,
            "CASH_DEPOSIT_SHARE": 1000,
            "DSCR": D("1.55"),
            "BANK_TO_GST_RATIO": D("0.99"),
            "KYC_MATCH": 0,
        },
    ),
    (
        "P12 missing data (no bureau score, DSCR, GST)",
        "INCONCLUSIVE",
        {
            "BUREAU_HISTORY_MONTHS": 36,
            "BUREAU_DPD30_12M": 0,
            "BUREAU_DPD90_24M": 0,
            "BUREAU_UTILISATION_BP": 3000,
            "BUREAU_ENQUIRIES_6M": 2,
            "VINTAGE_MONTHS": 40,
            "ABB": 60_000_000,
            "BOUNCE_COUNT": 0,
            "CASH_DEPOSIT_SHARE": 1500,
        },
    ),
    # ---- extension added 1 Dec (no fixtures v0 from Nikhil yet): edge profiles that test policy questions
    (
        "P13 debt-free, strong (DSCR missing, CCR-003/18)",
        "A or B",
        {
            "BUREAU_HISTORY_MONTHS": 84,
            "BUREAU_SCORE": 770,
            "BUREAU_DPD30_12M": 0,
            "BUREAU_DPD90_24M": 0,
            "BUREAU_UTILISATION_BP": 500,
            "BUREAU_ENQUIRIES_6M": 0,
            "VINTAGE_MONTHS": 96,
            "ABB": 180_000_000,
            "BOUNCE_COUNT": 0,
            "CASH_DEPOSIT_SHARE": 600,
            "BANK_TO_GST_RATIO": D("1.01"),
        },
    ),
    (
        "P14 strong but bank credits 1.35x GST (inflated)",
        "A (ratio scores 0)",
        {
            "BUREAU_HISTORY_MONTHS": 72,
            "BUREAU_SCORE": 765,
            "BUREAU_DPD30_12M": 0,
            "BUREAU_DPD90_24M": 0,
            "BUREAU_UTILISATION_BP": 2000,
            "BUREAU_ENQUIRIES_6M": 1,
            "VINTAGE_MONTHS": 80,
            "ABB": 150_000_000,
            "BOUNCE_COUNT": 0,
            "CASH_DEPOSIT_SHARE": 900,
            "DSCR": D("1.60"),
            "BANK_TO_GST_RATIO": D("1.35"),
        },
    ),
    (
        "P15 bureau history exactly 6 months (boundary)",
        "standard card",
        {
            "BUREAU_HISTORY_MONTHS": 6,
            "BUREAU_SCORE": 700,
            "BUREAU_DPD30_12M": 0,
            "BUREAU_DPD90_24M": 0,
            "BUREAU_UTILISATION_BP": 4000,
            "BUREAU_ENQUIRIES_6M": 3,
            "VINTAGE_MONTHS": 30,
            "ABB": 40_000_000,
            "BOUNCE_COUNT": 1,
            "CASH_DEPOSIT_SHARE": 2500,
            "DSCR": D("1.30"),
            "BANK_TO_GST_RATIO": D("0.95"),
        },
    ),
    (
        "P16 bureau only, no bank statements",
        "INCONCLUSIVE",
        {
            "BUREAU_HISTORY_MONTHS": 60,
            "BUREAU_SCORE": 760,
            "BUREAU_DPD30_12M": 0,
            "BUREAU_DPD90_24M": 0,
            "BUREAU_UTILISATION_BP": 2000,
            "BUREAU_ENQUIRIES_6M": 1,
            "VINTAGE_MONTHS": 70,
        },
    ),
    (
        "P17 thin-file strong with one HIGH fraud finding",
        "D (knock-out)",
        {
            "VINTAGE_MONTHS": 65,
            "ABB": 210_000_000,
            "BOUNCE_COUNT": 0,
            "CASH_DEPOSIT_SHARE": 800,
            "MONTHS_COVERED": 12,
            "DSCR": D("1.55"),
            "BANK_TO_GST_RATIO": D("1.00"),
            "FRAUD_HIGH_COUNT": 1,
        },
    ),
    (
        "P18 strong but KYC check could not run",
        "INCONCLUSIVE",
        {
            "BUREAU_HISTORY_MONTHS": 72,
            "BUREAU_SCORE": 780,
            "BUREAU_DPD30_12M": 0,
            "BUREAU_DPD90_24M": 0,
            "BUREAU_UTILISATION_BP": 1500,
            "BUREAU_ENQUIRIES_6M": 0,
            "VINTAGE_MONTHS": 90,
            "ABB": 220_000_000,
            "BOUNCE_COUNT": 0,
            "CASH_DEPOSIT_SHARE": 700,
            "DSCR": D("1.70"),
            "BANK_TO_GST_RATIO": D("1.00"),
            "KYC_MATCH": None,
        },
    ),
]


def main() -> None:
    loaded = load_scorecard_from_text(
        Path("config/scoring/scorecard_v1.yaml").read_text(encoding="utf-8")
    )
    print(
        f"scorecard {loaded.scorecard.scorecard_id} {loaded.scorecard.version} hash {loaded.hash[:16]}..."
    )
    print(
        f"{'profile':<50} {'card':<9} {'pts':>4} {'wt%':>4} {'raw':>4} {'grade':<13} {'expected':<15} caps"
    )
    grades: Counter[str] = Counter()
    for name, expected, values in PROFILES:
        merged = {
            **BASE_CLEAN,
            **values,
        }  # a value of None removes the fact (e.g. a check that could not run)
        facts = {k: Fact(v) for k, v in merged.items() if v is not None}
        r = score(loaded, facts)
        grades[r.grade] += 1
        caps = ",".join(c.cap_code for c in r.caps) or "-"
        print(
            f"{name:<50} {r.card:<9} {r.score_points:>4} {r.scored_weight_pct:>4} {r.raw_grade or '-':>4} "
            f"{r.grade:<13} {expected:<15} {caps}{'  reason=' + r.inconclusive_reason if r.inconclusive_reason else ''}"
        )
    print("distribution:", dict(sorted(grades.items())))


if __name__ == "__main__":
    main()
