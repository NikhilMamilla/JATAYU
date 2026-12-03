# Supplement: CCR-004 addendum A (A6-A9) and CCR-003 15.1 (N1, N2, N4)

Decided: Thu 3 Dec 2026, Nikhil (architecture lead).
Status: **ACCEPTED**. Where this record differs from `CCR-004-api-scoring.md` section 12 or
`CCR-003-finance-recon.md` section 15.1, this record wins — same convention as
`CCR-003-004-decisions.md` and `CCR-001-decisions.md`.
Lands in: contracts **v0.2.3**, the same single commit as `CCR-001-decisions.md` section F. This
record itself changes no code and does not bump `CONTRACT_VERSION`; its "Contract changes" section
continues that numbering so the two lists together are the whole 0.2.3 commit.

Legend: **C** = contracts type or validator, **K** = kernel or agent code, **CFG** =
`config/app.yaml`, **DOC** = documentation.

**A1-A5 and N3 are already decided** in `docs/contracts/decisions/CCR-001-decisions.md` section E
(Relayed items) — A1 `history_months`, A2 the DPD rename (also section C, J3), A3 the
`field_ev_ids` key-name validator, A4 `KycPack.subject`, A5 `BureauReport.report_kind`, and N3
(`narration_norm`'s producer). They are not repeated here; this record covers only A6-A9 and N1/N2/
N4, which touch `metrics.py`, `transactions.py` and `parsed.py` — not the parsed-document fields
Hansika owns.

**Read in full for this record:** `docs/contracts/requests/CCR-004-api-scoring.md` section 12 (items
A1-A9); `docs/contracts/requests/CCR-003-finance-recon.md` section 15.1 (N1-N4); `docs/architecture/
scoring/credit_risk_design.md` section 8 (the fact-building table rows 13-15, A6/A7) and section 7;
`src/saakshya/contracts/metrics.py`, `transactions.py`, `parsed.py`, `findings.py`; `src/saakshya/
contracts/money.py` (the `Paise` alias). Every claim about the code below cites the file and line as
read on branch `integration` (post-PR #20, commit `045e113`).

---

## A. Decisions

| # | Item | Decision | Reason | Lands in | Affects |
|---|------|----------|---------|----------|---------|
| A6 | Which `BANK_TO_GST_RATIO` the scorecard reads | **ACCEPTED.** The scorecard reads the Fraud agent's RANGE-period `BANK_TO_GST_RATIO` metric that covers the whole statement window. Exactly one such metric per run. Metrics for other periods (per-month/per-quarter) may exist and are ignored by the scorecard. More than one RANGE candidate for one run is a data error — **never first-wins**. The scorecard fact is **MISSING**, not a new INCONCLUSIVE value: `RiskFactorStatus` has only `OK` and `MISSING` (`risk.py:58-60`), and a MISSING factor carries no `observed_text` (`risk.py:86-94`) — that fails closed, since enough missing weight makes the overall grade INCONCLUSIVE on its own. The Credit-Risk agent names the ambiguity in `AgentOutput.missing`, for example `"AMBIGUOUS_METRIC:BANK_TO_GST_RATIO"`. No new contract value. Confirmed against `credit_risk_design.md` row 13, which already flags "several periods: which one" as open. | A silent first-wins pick would make the grade depend on list/iteration order, which is exactly the determinism guard (W1-10) exists to catch. | K | Sathwik (writes exactly one RANGE metric per run), Rishith (selects it, refuses on ambiguity) |
| A7 | Scope of `FRAUD_CRITICAL_COUNT`/`FRAUD_HIGH_COUNT` | **ACCEPTED.** Both count `OPEN` findings with `agent == FRAUD` only. Intake's scan findings (`HIDDEN_TEXT`, `TAMPER_METADATA`, `ACTIVE_CONTENT`, `INJECTION_PHRASE` — confirmed registered in `FINDING_CODES`, CCR-001-decisions.md item 9) are **not** counted in the scorecard; they stay visible to the Challenger, Policy and the officer through their own findings. Confirmed against `credit_risk_design.md` row 14-15 ("scope to confirm (A7)"). | A hidden-text finding would otherwise cap the risk grade at E, double-punishing a document-quality issue the officer can override through the objection gate, on top of whatever the Challenger/Policy already do with it. | K | Rishith |
| A8 | Vintage date | **ACCEPTED.** Vintage = full calendar months since `LoanApplication.date_of_commencement`, computed through `ctx.clock` (never wall-clock, matching the architecture's "time is passed in" rule for kernel purity, `saakshya_architecture.md` section 5.1 L1 `kernel/*`). A difference between `date_of_commencement` and `UdyamRecord.date_of_incorporation` is **not** an identity failure by itself — confirmed against `credit_risk_design.md` row 7 and row 20 ("commencement and incorporation can legitimately differ"). | A firm can incorporate years before or after it starts trading; conflating the two dates would misclassify genuine businesses as an identity mismatch. | K | Rishith |
| A9 | One value per metric per run | **ACCEPTED.** `ABB`, `BOUNCE_COUNT`, `CASH_DEPOSIT_SHARE`, `MONTHS_COVERED` are each exactly one RANGE-period `Metric` per run; `DSCR` is exactly one FY-period `Metric` per run. The scorecard selects by period type (`Period` kind, `RANGE` or `FY`); zero candidates is `MISSING`; more than one candidate is also `MISSING` — **never first-wins**, same rule and same reason as A6 (`RiskFactorStatus` has no value for "ambiguous", `risk.py:58-60`; the Credit-Risk agent names which metric was ambiguous in `AgentOutput.missing`). No new contract value. Confirmed against `credit_risk_design.md` rows 8-12 ("one value per run? (A9)"). | Same determinism reasoning as A6: a scorecard whose answer depends on which metric happened to be written or read first is not reproducible, which breaks the Week-4 accuracy run's whole premise. | K | Sathwik, Rishith |
| N1 | Strict integers on every paise/bps/count field | **ACCEPTED.** Every field below becomes a strict int (`bool` refused; today lax pydantic accepts `True` and silently stores it as `1` — reproduced by reading `Transaction.amount_paise` at `transactions.py:43` and `BankStatement.opening_balance_paise` at `parsed.py:48`, neither of which is `StrictInt` or carries `Field(strict=True)`). **Shared alias found and reused:** `money.py`'s `Paise = Annotated[int, Field(ge=0)]` (`money.py:17`) already names the one alias every non-negative paise field should use; add `strict=True` to its `Field(...)` so every current user of `Paise` is fixed by one edit. Fields that are signed, can be negative, or predate the alias get `Field(strict=True, ...)` added individually (they cannot adopt `Paise`, which is non-negative only). Precedent already in the codebase for rejecting `bool` on an `int`-typed value: `Metric._reject_bool_value_before_int_coercion` (`metrics.py:56-65`), a `mode="before"` validator — the same technique, or plain `Field(strict=True)`, works field-by-field. **Every field changed** (fixed via the `Paise` alias, so no per-field edit beyond the one alias line): `parsed.py` `GstReturn.{taxable_outward,zero_rated,nil_exempt,non_gst,igst,cgst,sgst,cess}_paise`; `ItrReturn.gross_receipts_paise`; `FinancialStatements.{revenue_from_operations,depreciation,finance_cost,current_maturities_ltd,total_borrowings}_paise`; `LoanApplication.requested_amount_paise`; `proposal.py` `ProposalScenario.{amount,emi}_paise`, `LoanProposal.{amount,emi}_paise`. **Fields needing an individual `Field(strict=True, ...)` edit** (plain `int`, not the `Paise` alias, because they are signed/optional/predate it): `transactions.py` `Transaction.amount_paise` (`:43`), `Transaction.balance_after_paise` (`:44`); `parsed.py` `BankStatement.opening_balance_paise`/`closing_balance_paise` (`:48-49`), `ItrReturn.net_profit_paise` (`:129`, signed), `FinancialStatements.profit_after_tax_paise` (`:145`, signed), `BureauReport.dpd30_12m_count`/`dpd90_24m_count` (renamed per CCR-001 J3; `:207-208` today), `BureauReport.utilisation_bp` (`:209`), `BureauReport.enquiries_6m_count` (`:210`), `BureauReport.account_count` (`:211`); `formulas.py` `EmiAmortReq.principal_paise`/`rate_bps` (`:26-27`), `MaxPrincipalReq.emi_capacity_paise`/`rate_bps` (`:36-37`), `DscrReq.profit_after_tax_paise`/`depreciation_paise`/`finance_cost_paise`/`principal_repayment_paise` (`:46-49`), `DscrEmiCapacityReq.cfads_annual_paise`/`existing_debt_service_annual_paise` (`:57-58`); `cam.py` `CamVersion.deleted_count` (`:70`, a count, included for the same reason); `documents.py` `Document.page_count` (`:30`, a count field by name, included for consistency though lower risk); `proposal.py` `ProposalScenario.tenure_months`/`rate_bps` (`:38`, `:40`), `LoanProposal.tenure_months`/`rate_bps` (`:56`, `:58`); `formulas.py` `EmiAmortReq.tenure_months` (`:28`), `MaxPrincipalReq.tenure_months` (`:38`); `parsed.py` `LoanApplication.tenure_months` (`:227`); `evidence.py` `Evidence.confidence_pct` (`:34`, `int \| None`, strict on the non-`None` branch); `risk.py` `RiskAssessment.scored_weight_pct` (`:135`). **Out of scope:** `AgentOutput.duration_ms`/`AgentMessage.duration_ms` (`agent_io.py:88,138`) — not a paise/bps/count field, not raised in either original ask. Existing tests that construct any strict-int field above from a `bool` or `str` value must be listed in the 0.2.3 migration note (`docs/contracts/decisions/0.2.3-migration.md`), not edited blindly — checked at the time of this record: none do; two comments (`tests/finance/test_cashflow.py:260`, `tests/finance/test_bounces_balances_dedupe.py:362`) and one design-doc line (`docs/architecture/finance/finance_design.md:20`) describe the gap N1 closes and go stale once it ships, listed in the migration note. | A `bool` silently becoming `1` paise or `1` bps is exactly the kind of error that survives validation and corrupts a downstream sum without ever raising — the two reproductions Sathwik cites (T-FLOW-10, T-ABB-12) are proof this already happens, not a hypothetical. | C | Sathwik, Rishith |
| N2 | `Metric.inconclusive_reason` for invalid kernel inputs | **ACCEPTED.** `MetricInconclusiveReason` (`metrics.py:26-28`, confirmed today as `ZERO_DENOMINATOR \| MISSING_INPUT \| NO_FINANCIALS \| INSUFFICIENT_PERIOD`) gains exactly `NEGATIVE_INPUT`, `OVERFLOW`, `NON_FINITE`, `OUT_OF_RANGE` — Sathwik's original four. The A6/A9 "more than one candidate, never first-wins" rule does **not** add a fifth value here: a multi-candidate `Metric` selection is a scorecard-level `MISSING` fact (A6/A9 above), not a kernel-level `Metric.inconclusive_reason`, so it carries no new contract value at all. | Without this, four of the kernel's own invalid-input reasons have no contract value and the metric is silently dropped into `AgentOutput.missing` instead of being written with a reason — exactly `contract_adapter.METRIC_REASON`'s own gap, per Sathwik's note. | C | Sathwik (adapts after 0.2.3 ships) |
| N4 | Cross-row checks inside `BankStatement` | **ACCEPTED as a contract validator.** Confirmed gap: `BankStatement._transactions_consistent` (`parsed.py`, the validator covering `account_no_hash`) checks only `txn.account_no_hash != self.account_no_hash`; it does not check `statement_id` or `account_holder_key`, even though every `Transaction` carries both (`transactions.py:36-37`). Add both checks to the same validator: every row's `statement_id == self.statement_id` and `account_holder_key == self.account_holder_key`. Sathwik's kernel-side check (`contract_adapter.case_rows`) stays as a defensive second layer — this is additive, not a replacement. | A statement built from rows with the wrong `statement_id`/`account_holder_key` is a producer bug the contract should catch at construction, not three layers downstream in the kernel. | C | Sathwik |

## B. Contract changes this supplement causes (continuing CCR-001-decisions.md section F)

23. `money.py`: add `strict=True` to the `Paise` alias's `Field(...)` (N1). Fixes every field listed
    above that already uses `Paise` with no further per-field edit.
24. `transactions.py`: add `Field(strict=True, ...)` to `Transaction.amount_paise` and
    `balance_after_paise` (N1).
25. `parsed.py`: add `Field(strict=True, ...)` to `BankStatement.opening_balance_paise`/
    `closing_balance_paise`, `ItrReturn.net_profit_paise`, `FinancialStatements.profit_after_tax_
    paise`, `BureauReport.dpd30_12m_count`/`dpd90_24m_count`/`utilisation_bp`/`enquiries_6m_count`/
    `account_count`, `LoanApplication.tenure_months` (N1; the DPD rename itself is CCR-001 J3,
    item 17 of that record's section F).
26. `formulas.py`: add `Field(strict=True, ...)` to every paise/bps field on `EmiAmortReq`,
    `MaxPrincipalReq`, `DscrReq`, `DscrEmiCapacityReq` listed in N1 above, plus
    `EmiAmortReq.tenure_months` and `MaxPrincipalReq.tenure_months`.
27. `proposal.py`: add `Field(strict=True, ...)` to `ProposalScenario.tenure_months`/`rate_bps`
    and `LoanProposal.tenure_months`/`rate_bps` (N1; the `*_paise` fields on both classes are
    already fixed by item 23's `Paise`-alias edit).
28. `evidence.py`: add `strict=True` to `Evidence.confidence_pct`'s `Field(...)` (N1).
29. `risk.py`: add `strict=True` to `RiskAssessment.scored_weight_pct`'s `Field(...)` (N1).
30. `cam.py`: add `Field(strict=True, ...)` to `CamVersion.deleted_count` (N1).
31. `documents.py`: add `Field(strict=True, ...)` to `Document.page_count` (N1).
32. `metrics.py`: extend `MetricInconclusiveReason` with `NEGATIVE_INPUT`, `OVERFLOW`, `NON_FINITE`,
    `OUT_OF_RANGE` (N2).
33. `parsed.py`: `BankStatement._transactions_consistent` (or an added validator) checks every
    `Transaction.statement_id == self.statement_id` and `account_holder_key == self.account_holder_
    key`, alongside the existing `account_no_hash` check (N4).
34. `docs/architecture/scoring/credit_risk_design.md`: update rows 13-15 (A6/A7) and rows 7/20 (A8)
    from "AMBIGUOUS"/"to confirm" to the decisions above, once 0.2.3 ships (DOC, not a contracts
    edit — Rishith's file, listed here only so the cross-reference does not go stale).

Nothing else from CCR-004 addendum A (A6-A9) or CCR-003 15.1 (N1, N2, N4) was found open against the
code read for this record. **No PENDING ITEMS from Hansika's or Rishith's CCR addenda** were found at
the time of this read (commit `045e113`) beyond what CCR-001-decisions.md section E already covers;
if either adds new items before the Fri 4 Dec 12:00 close, they are **PENDING NIKHIL** and are not
decided here.
