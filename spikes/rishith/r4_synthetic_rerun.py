"""Spike R4 rerun (Step 3, Thu 3 Dec): Nikhil's synthetic scenarios through config/scoring/scorecard_v1.yaml.

Throwaway experiment (never imported by src). Run inside the dev container:
    docker compose -f docker/docker-compose.yml run --rm -T dev python spikes/rishith/r4_synthetic_rerun.py <cli_out_dir>
<cli_out_dir> holds the output of `python -m synthetic.generator --scenario <name> --seed 1 --out <cli_out_dir>` for the
four scenarios; the script checks that the bundles it builds in Python are byte-identical to those files.

Facts are built the way the fact table says (docs/architecture/scoring/credit_risk_design.md section 8), using only
the kernel/finance functions and the parsed documents. Every fact is tagged:
  PARSED      read from a parsed document field (what the Credit-Risk agent will read; that agent is a STUB today)
  KERNEL      computed by a kernel/finance function (the Cash-Flow agent that will call it is a STUB today)
  IDENTITY    computed by agents/credit_risk/identity.py
  ASSUMPTION  a stand-in for something no agent or contract produces yet (said why)
  MISSING     not available; the scorecard sees no fact
Pass 1 (strict) uses PARSED/KERNEL/IDENTITY only. Pass 2 adds the ASSUMPTION stand-ins. Bands are NOT tuned.
"""

from __future__ import annotations

import filecmp
import sys
import tempfile
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c

from saakshya.agents.credit_risk.identity import check_pan, compare_names
from saakshya.contracts.formulas import DscrReq
from saakshya.kernel.finance.balances import average_daily_balance
from saakshya.kernel.finance.bounces import bounce_count
from saakshya.kernel.finance.cashflow import cash_deposit_share, classify_credits
from saakshya.kernel.finance.contract_adapter import case_rows
from saakshya.kernel.finance.numeric import is_inconclusive
from saakshya.kernel.finance.periods import coverage_of
from saakshya.kernel.finance.registry import calc
from saakshya.kernel.finance.rows import statement_bounds
from saakshya.kernel.scoring import Fact, load_scorecard_from_text, score

AS_OF = date(
    2026, 4, 1
)  # ASSUMPTION: the run's clock, the day after the generated statements end (2026-03-31)
BOUNCE_LOOKBACK_MONTHS = 6  # config value named in kernel/finance/bounces.py
HISTORY_STAND_IN = (
    60  # ASSUMPTION for pass 2 only: BureauReport.history_months arrives in contracts 0.2.3 (A1)
)


@dataclass
class Tagged:
    value: int | Decimal | None
    tag: str
    note: str = ""


def full_months_between(start: date, end: date) -> int:
    months = (end.year - start.year) * 12 + (end.month - start.month)
    return months - 1 if end.day < start.day else months


def build_facts(bundle: object) -> dict[str, Tagged]:
    b = bundle  # CaseBundle
    facts: dict[str, Tagged] = {}

    # ---- bureau (rows 1-6, 22): PARSED; contracts 0.2.2 field names
    bureau = b.bureau_reports[0] if b.bureau_reports else None  # type: ignore[attr-defined]
    if bureau is None:
        for code in (
            "BUREAU_SCORE",
            "BUREAU_DPD30_12M",
            "BUREAU_DPD90_24M",
            "BUREAU_UTILISATION_BP",
            "BUREAU_ENQUIRIES_6M",
        ):
            facts[code] = Tagged(None, "MISSING", "no BureauReport")
    else:
        facts["BUREAU_SCORE"] = Tagged(bureau.bureau_score, "PARSED")
        facts["BUREAU_DPD30_12M"] = Tagged(
            bureau.dpd30_12m_count,
            "ASSUMPTION",
            "0.2.2 dpd_12m_count read as 30+ DPD (A2 rename landed in 0.2.3)",
        )
        facts["BUREAU_DPD90_24M"] = Tagged(
            bureau.dpd90_24m_count,
            "ASSUMPTION",
            "0.2.2 dpd_24m_count read as 90+ DPD (A2 rename landed in 0.2.3)",
        )
        facts["BUREAU_UTILISATION_BP"] = Tagged(bureau.utilisation_bp, "PARSED")
        facts["BUREAU_ENQUIRIES_6M"] = Tagged(bureau.enquiries_6m_count, "PARSED")
    facts["BUREAU_HISTORY_MONTHS"] = Tagged(
        None, "MISSING", "no history_months field before contracts 0.2.3 (A1)"
    )

    # ---- vintage (row 7)
    app = b.loan_applications[0] if b.loan_applications else None  # type: ignore[attr-defined]
    if app is not None and app.date_of_commencement is not None:
        facts["VINTAGE_MONTHS"] = Tagged(
            full_months_between(app.date_of_commencement, AS_OF),
            "PARSED",
            f"commencement to {AS_OF} (clock ASSUMPTION)",
        )
    else:
        facts["VINTAGE_MONTHS"] = Tagged(None, "MISSING", "no date_of_commencement")

    # ---- bank metrics (rows 8-11): KERNEL, applicant statements only
    rows = case_rows(b.bank_statements)  # type: ignore[attr-defined]
    applicant = [s for s in rows.statements if s.holder_role == "APPLICANT"]
    applicant_ids = {s.statement_id for s in applicant}
    txns = [t for t in rows.txns if t.statement_id in applicant_ids]
    periods = {s.statement_id: statement_bounds(s) for s in applicant}
    abb = average_daily_balance(applicant, txns)
    facts["ABB"] = Tagged(
        None if is_inconclusive(abb.value) else abb.value,
        "KERNEL",
        f"average_daily_balance {abb.status}",
    )
    bounces = bounce_count(txns, periods, BOUNCE_LOOKBACK_MONTHS)
    facts["BOUNCE_COUNT"] = Tagged(
        None if is_inconclusive(bounces.count) else bounces.count,
        "KERNEL",
        f"bounce_count {bounces.status}, {bounces.months_used} months",
    )
    applicant_keys = frozenset(s.account_holder_key for s in applicant)
    classes = classify_credits(txns, periods, applicant_keys, frozenset())
    share = cash_deposit_share(txns, classes)
    facts["CASH_DEPOSIT_SHARE"] = Tagged(
        None if is_inconclusive(share.share) else share.share, "KERNEL", "cash_deposit_share"
    )
    facts["MONTHS_COVERED"] = Tagged(
        len(coverage_of(periods.values()).full_months), "KERNEL", "coverage_of full months"
    )

    # ---- DSCR (row 12): KERNEL via FormulaPort.calc on the financial statements
    fs = b.financial_statements[0] if b.financial_statements else None  # type: ignore[attr-defined]
    if fs is not None:
        result = calc(
            DscrReq(
                profit_after_tax_paise=fs.profit_after_tax_paise,
                depreciation_paise=fs.depreciation_paise,
                finance_cost_paise=fs.finance_cost_paise,
                principal_repayment_paise=fs.current_maturities_ltd_paise,
            )
        )
        text = result.value_text if result.status != "INCONCLUSIVE" else None
        facts["DSCR"] = Tagged(
            None if text is None else Decimal(text),
            "KERNEL",
            f"calc(DscrReq) {result.status}; principal = current_maturities_ltd",
        )
    else:
        facts["DSCR"] = Tagged(None, "MISSING", "no FinancialStatements")

    # ---- BANK_TO_GST_RATIO (row 13): written by the Fraud agent (STUB); definition ambiguous (A6 PENDING)
    facts["BANK_TO_GST_RATIO"] = Tagged(None, "MISSING", "Fraud agent STUB; A6 period rule PENDING")

    # ---- fraud counts (rows 14-15): Fraud agent STUB, kernel/recon is an empty scaffold
    facts["FRAUD_CRITICAL_COUNT"] = Tagged(None, "MISSING", "no fraud detector yet")
    facts["FRAUD_HIGH_COUNT"] = Tagged(None, "MISSING", "no fraud detector yet")

    # ---- KYC_MATCH (row 16): IDENTITY
    names = [x.applicant_name for x in b.loan_applications]  # type: ignore[attr-defined]
    names += [x.name for x in (*b.kyc_packs, *b.udyam_records, *b.bureau_reports)]  # type: ignore[attr-defined]
    pans = [
        x.pan for x in (*b.loan_applications, *b.kyc_packs, *b.udyam_records, *b.bureau_reports)
    ]  # type: ignore[attr-defined]
    names = [n for n in names if n]
    pans = [p for p in pans if p]
    if len(names) < 2 or len(pans) < 2:
        facts["KYC_MATCH"] = Tagged(None, "MISSING", "a required name or PAN is missing")
    else:
        outcomes = {str(compare_names(names[0], other).outcome) for other in names[1:]}
        checks = [check_pan(p) for p in pans]
        pan_ok = all(c.valid for c in checks) and len({c.canonical for c in checks}) == 1
        pan_reasons = sorted({c.reason for c in checks})
        match = 1 if pan_ok and outcomes == {"MATCH"} else 0
        facts["KYC_MATCH"] = Tagged(
            match,
            "IDENTITY",
            f"names {sorted(outcomes)}, PAN checks {pan_reasons}, equal={len(set(pans)) == 1}",
        )
    return facts


def stand_ins(facts: dict[str, Tagged], label: object, fraud_severity: str) -> dict[str, Tagged]:
    """Pass 2: ASSUMPTION stand-ins. Fraud counts come from the scenario LABEL (the answer key), only to see what the
    scorecard does once a detector exists; a real run never reads labels."""
    out = dict(facts)
    lab = label  # ScenarioLabel
    if out["BUREAU_SCORE"].value is not None:
        out["BUREAU_HISTORY_MONTHS"] = Tagged(
            HISTORY_STAND_IN, "ASSUMPTION", "stand-in until 0.2.3 history_months"
        )
    outcome = lab.expected_outcome  # type: ignore[attr-defined]
    if outcome == "MULTIHOP_NOT_ASSESSABLE":
        return out  # the detector cannot confirm or clear the cycle: fraud counts stay MISSING
    circular = [f for f in lab.expected_findings if f.code == "CIRCULAR_TRADING"]  # type: ignore[attr-defined]
    crit = len(circular) if fraud_severity == "CRITICAL" else 0
    high = len(circular) if fraud_severity == "HIGH" else 0
    out["FRAUD_CRITICAL_COUNT"] = Tagged(
        crit, "ASSUMPTION", f"from label, severity {fraud_severity}"
    )
    out["FRAUD_HIGH_COUNT"] = Tagged(high, "ASSUMPTION", f"from label, severity {fraud_severity}")
    return out


def run(loaded: object, title: str, facts: dict[str, Tagged]) -> tuple[str, str]:
    result = score(loaded, {k: Fact(v.value) for k, v in facts.items() if v.value is not None})  # type: ignore[arg-type]
    caps = ",".join(c.cap_code for c in result.caps) or "-"
    reason = f" reason={result.inconclusive_reason}" if result.inconclusive_reason else ""
    print(
        f"  {title:<34} card={result.card:<9} pts={result.score_points:>3} wt%={result.scored_weight_pct:>3} "
        f"raw={result.raw_grade or '-':<2} grade={result.grade:<12} caps={caps}{reason}"
    )
    return result.grade, caps


def check_cli_output(cli_dir: Path, bundles: dict[str, object]) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        for name, bundle in bundles.items():
            bundle.to_json_files(Path(tmp))  # type: ignore[attr-defined]
            case_dir = Path(tmp) / bundle.case_id  # type: ignore[attr-defined]
            cli_case = cli_dir / bundle.case_id  # type: ignore[attr-defined]
            files = sorted(p.name for p in case_dir.iterdir())
            match, mismatch, errors = filecmp.cmpfiles(case_dir, cli_case, files, shallow=False)
            print(
                f"  {name:<28} {len(match)} files identical to the CLI output, mismatch={mismatch}, missing={errors}"
            )


def main() -> None:
    cli_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    loaded = load_scorecard_from_text(
        Path("config/scoring/scorecard_v1.yaml").read_text(encoding="utf-8")
    )
    print(
        f"scorecard {loaded.scorecard.scorecard_id} {loaded.scorecard.version} hash {loaded.hash[:16]}... (bands untouched)"
    )
    scenarios = {
        "A_clean": build_scenario_a(seed=1),
        "B_circular": build_scenario_b(seed=1),
        "B_circular_single_account": build_scenario_b(seed=1, include_related_statements=False),
        "C_hidden_instruction": build_scenario_c(seed=1),
    }
    if cli_dir is not None:
        print("CLI check:")
        check_cli_output(cli_dir, {k: v[0] for k, v in scenarios.items()})

    built = {name: build_facts(bundle) for name, (bundle, _) in scenarios.items()}
    for name, (bundle, label) in scenarios.items():
        facts = built[name]
        print(f"\n{name}  (label expected_outcome={label.expected_outcome})")
        for code, t in facts.items():
            print(f"    {code:<22} {str(t.value):<14} {t.tag:<10} {t.note}")
        run(loaded, "pass 1 strict", facts)
        run(loaded, "pass 2 stand-ins (fraud HIGH=label)", stand_ins(facts, label, "HIGH"))
        no_history = {
            **stand_ins(facts, label, "HIGH"),
            "BUREAU_HISTORY_MONTHS": facts["BUREAU_HISTORY_MONTHS"],
        }
        run(loaded, "pass 2 without history stand-in", no_history)
        if label.expected_outcome == "BLOCKED":
            run(loaded, "pass 2 stand-ins (fraud CRITICAL)", stand_ins(facts, label, "CRITICAL"))

    # C must equal A: the hidden instruction changes nothing the scorecard sees
    a, c = built["A_clean"], built["C_hidden_instruction"]
    same = {k: a[k].value for k in a} == {k: c[k].value for k in c}
    print(f"\nC facts identical to A facts: {same}")
    bundle_c, label_c = scenarios["C_hidden_instruction"]
    bad_ids = {e for d in label_c.planted_defects for e in d.ev_ids}
    planted = [e for e in bundle_c.evidence if e.ev_id in bad_ids]
    texts = [e.text_excerpt for e in planted]
    print(f"C planted evidence rows: {len(planted)}; excerpt: {texts[0][:80]!r}")
    print(
        f"instruction text reaches any fact value: {any(t and t in str(v.value) for t in texts for v in c.values())}"
    )


if __name__ == "__main__":
    main()
