# CCR-002: LLM port, policy, proposal, objection and CAM types — decisions

Decided Thu 3 Dec 2026, Nikhil. Status: ACCEPTED.

Compared against `docs/contracts/requests/CCR-002-llm-policy-cam.md` (Saket, read-only from
`origin/feat/saket-llm-policy-cam`, not merged). Where this record differs from CCR-002, this
record wins. Lands in contracts v0.2.4 (`docs/contracts/decisions/0.2.4-checklist.md`).

## D1. LLM types

| Decision | Reason | Lands in | Affects |
|---|---|---|---|
| **ACCEPTED WITH EDITS.** New `contracts/llm.py`: `ModelTier`, `LLMStatus`, `LLMRequest`, `LLMResult`, `CachedResponse`, `LLMCallRecord`. `LLMResult`/`LLMCallRecord` move out of `agent_io.py`; `agent_io` re-exports them (one definition only). `LLMRequest.prompt_id` is NOT validated against a registry (the `llm` layer owns the prompt registry). `evidence_ids` is `tuple[EvidenceId, ...]`, the validated type. `LLMResult.parsed_json` rejects any `float` anywhere, recursively. `LLMPort.generate_text(req) -> LLMResult`, `generate_structured(req) -> LLMResult`; never raises for a model failure. | A model failure must come back as a value, not an exception (architecture failure modes 8/9). The old `LLMResult(text, call)` with `model_digest: str = Field(min_length=1)` could not represent "no model answered". | `llm.py`, `agent_io.py`, `ports.py` | Every importer of `LLMResult`/`LLMCallRecord`/`LLMPort` (grep-confirmed: `agent_io.py`, `ports.py`, `__init__.py`, `tests/contracts/test_agent_io.py`, `tests/contracts/test_ports.py`) |

## D2. Cache and call-log ports

| Decision | Reason | Lands in | Affects |
|---|---|---|---|
| **ACCEPTED.** `LLMCachePort.get(key) -> CachedResponse \| None`, `.put(key, response)`; `LLMCallLogPort.record(call)`. `key` must match `^[0-9a-f]{64}$`, documented, enforced by whichever concrete implementation builds the key (none exists yet). `AgentContext` unchanged: the `llm` layer, not agents, receives these. | `llm` may not import `store` directly (layering); it needs its own ports, same pattern as every other port. | `ports.py` | None yet (no concrete implementation exists) |

## D3. Policy types

| Decision | Reason | Lands in | Affects |
|---|---|---|---|
| **ACCEPTED WITH EDITS.** `PolicyRule` gains `fact_code`, `operator` (LTE/GTE/LT/GT/EQ/IN/NOT_IN/BETWEEN/IS_TRUE/IS_FALSE), `threshold` (strict int \| Decimal-as-string \| bool \| str \| tuple of those \| `None`, never float), `stage` (PRE_STRUCTURING default \| PROPOSAL), `on_unknown` (FAIL \| WARN; HARD requires FAIL), `severity_on_fail`, `clause_ref` (`^POL-\d+(\.\d+)*$`), `rationale`. `params` kept for compatibility. `rule_id` pattern `^[A-Z][A-Z0-9_-]{2,39}$`, NOT validated against `RULE_CODES` (policy file is versioned data). `PolicyResult` adds `reason_code` (PASS/FAIL_THRESHOLD/UNKNOWN_FACT/UNKNOWN_TYPE), `clause_ref`, `stage`. `PolicyBundle` adds `policy_id`, `synthetic: bool`, `pricing` (`dict[RiskGrade, int]`, all 5 non-INCONCLUSIVE grades required, 0..10000 strict), `structuring` (`min_ticket_paise`, `rounding_unit_paise`, `max_scenarios<=3`, `tenure_options_months`). `policy_hash` = sha256 of the canonical JSON of the validated bundle, documented not computed here. `PolicyEnginePort.evaluate(bundle, facts: Mapping[str, FactValue \| None], ev_ids: Mapping[str, tuple[EvidenceId,...]], stage: PolicyStage \| None) -> tuple[PolicyResult,...]`. | `rule_id` validated against a per-edit-changing registry would defeat the point of a versioned policy file. Every other addition closes a real typing gap Saket's engine already needs (G3-G6 in his gap list). | `policy.py`, `ports.py` | `tests/contracts/test_policy.py`, `tests/contracts/test_ports.py`, `tests/store/test_agent_writer.py`, `tests/store/test_decisions.py` |

## D4. Finding codes

| Decision | Reason | Lands in | Affects |
|---|---|---|---|
| **ACCEPTED.** `POLICY_HARD_FAIL`, `POLICY_SOFT_FAIL`, `POLICY_UNKNOWN_FACT`, `NO_FEASIBLE_STRUCTURE` added to `FINDING_CODES`/`FINDING_CODE_META`, copying the pattern `KYC_IDENTITY_MISMATCH`/`UDYAM_INVALID`/`RISK_INCONCLUSIVE` already use: no `required_ev_kinds` override. When evidence exists it falls through to the basis-level rule (CONTRADICTION/INFERRED accepts kind-T or kind-F, which covers the metric/field evidence a policy rule judged); with none available the finding uses basis MISSING with its own `no_txn_reason`. No other code's evidence rule is relaxed. | Policy findings cite whatever evidence the judged metric/fact has, which is usually kind-F, not kind-T — the existing non-transaction pattern already handles this without a new mechanism. | `codes.py`, `findings.py` | None (additive) |

## D5. Objection extras

| Decision | Reason | Lands in | Affects |
|---|---|---|---|
| **ACCEPTED, including Saket's proposal.** `Objection` gains `origin` (RULE default \| LLM), `phase` (PRE_CAM default \| POST_CAM), `checklist_item_id: str \| None`, and `basis: FactBasis` (defaults `OBSERVED`; added here, not in CCR-002 item 5's own field list, but required by the validator it does ask for — "basis INFERRED" for an LLM-origin objection presupposes the field exists). Validator: `origin == LLM` requires `severity <= MEDIUM`, `blocker_class == OVERRIDABLE`, `basis == INFERRED`. Approval semantics (Nikhil's decision): an LLM-origin objection is advisory — shown, answerable, in the CAM, never blocks and never requires an answer. One shared function, `review.objection_blocks_approval(objection) -> bool` (`True` only for OPEN + origin RULE), used by all four sites that decide approvability: `store/decisions.py`, `store/lifecycle.get_review_packet`, `api/lifecycle_services._blocking_view`, `api/dev_services._blocking` (STOP escalated 3 Dec: the logic lived in more places than store/decisions.py and the review packet builder; resolved as one shared function, all four sites updated, the two API edits in their own commit). | A hallucinating model must not block or silently clear a case; only deterministic checks create blockers. | `objections.py`, `review.py` (types, commit 1); `store/decisions.py`, `store/lifecycle.py`, `api/lifecycle_services.py`, `api/dev_services.py` (behaviour, commit 2) | The approval invariant, `ReviewPacket.blocking`, both API blocking views |

## D6. Proposal types

| Decision | Reason | Lands in | Affects |
|---|---|---|---|
| **ACCEPTED.** `BindingConstraint` adds `MIN_TICKET`, `TENURE_LIMIT`, `NONE_FEASIBLE`; `REQUESTED` is NOT renamed. `ProposalScenario.label` becomes `REQUESTED \| RECOMMENDED \| CONSERVATIVE` (was free text). `LoanProposal` adds `sanctionable: bool`, `rounding_unit_paise: Paise`, `rationale_claim_ids: tuple[ClaimId,...]`. Validators: `NONE_FEASIBLE` requires `amount_paise == 0`, `emi_paise == 0`, `sanctionable is False`; `sanctionable is True` requires `binding_constraint != NONE_FEASIBLE` and `amount_paise > 0`. `scenarios` max 3 unchanged. | Structuring needs a way to represent "no feasible structure" without a sentinel amount, and a closed scenario-label vocabulary the CAM/UI can render without free text. | `proposal.py` | `compute_proposal_hash`'s golden value (no literal pinned anywhere; see CHANGELOG) |

## D7. CAM types

| Decision | Reason | Lands in | Affects |
|---|---|---|---|
| **ACCEPTED.** `PlaceholderSpec(kind: PAISE\|RATIO\|COUNT\|PERCENT_BP\|DATE\|TEXT, value_text: str)`. `Claim` adds `section` (non-empty str), `placeholders: dict[str, PlaceholderSpec]` (keys `^[A-Z][A-Z0-9_]{0,39}$`); `claim_code` now validated against `CLAIM_CODES`. `CamSentence` adds `origin` (TEMPLATE default \| LLM). `CamVersion` adds `total_candidate_sentences` (strict int >= 0, **defaults to 0** — Nikhil's own call, not specified by CCR-002 item 7, to avoid breaking every existing minimal `CamVersion` fixture), `fallback_used: bool`, `insufficient_evidence: bool`; validator `deleted_count <= total_candidate_sentences`. `ids.make_claim_id(case_id, run_no, claim_code, params, ev_ids) -> ClaimId`: sha256 of canonical JSON of the sorted inputs, shortened `CLAIM-{16 hex}` in the existing id-builder style. | The CAM verifier needs declared placeholders and sentence origin to check coverage and flag fallback use. | `cam.py`, `ids.py` | `compute_cam_hash`'s golden value (same note as D6) |

## D8. Registries

| Decision | Reason | Lands in | Affects |
|---|---|---|---|
| **ACCEPTED WITH EDITS.** `CLAIM_CODES` gets its first starter list: the 17 codes CCR-002 section 8 names. `Claim.claim_code` is now validated against it. `RULE_CODES` gets the 14 shipped v1 policy ids (confirmed by reading the YAML on `origin/feat/saket-llm-policy-cam`: `POL-AMT-001`, `POL-TEN-001`, `POL-DSCR-001`, `POL-BNC-001`, `POL-KYC-001`, `POL-UDY-001`, `POL-SEC-001`, `POL-RSK-001`, `POL-VIN-001`, `POL-BUR-001`, `POL-BUR-002`, `POL-REC-001`, `POL-CSH-001`, `POL-CON-001` — matches CCR-002's own list exactly, no discrepancy). NOT enforced on `PolicyRule.rule_id` (D3). `OBJECTION_CODES` keeps `AGENT_FAILED` and adds exactly the 11 checklist ids in `challenger_design.md` section 2 (copied verbatim: `CHK_POLICY_HARD`, `CHK_CRITICAL_FINDING`, `CHK_AGENT_FAILED`, `CHK_AGENT_INCONCLUSIVE`, `CHK_GST_MISSING`, `CHK_FALLBACK_USED`, `CHK_MISSING_MONTHS`, `CHK_STALE_BUREAU`, `CHK_NEAR_LIMIT`, `CHK_CONTRADICTION`, `CHK_BINDING_NOT_REQUESTED` — section 3's `CHK_CAM_INSUFFICIENT_EVIDENCE` is NOT included, since the instruction named section 2 specifically). `Objection.code` is validated against `OBJECTION_CODES` exactly as today — only for the `ev_ids`-exemption decision, not as a blanket code validator. No `PROMPT_IDS` registry in contracts (the `llm` layer owns it). | Fail-closed registries must not reject every real code an owner emits once that owner has a real starter list. | `codes.py` | `Claim`, `PolicyRule` (unaffected — not enforced), `Objection` |

## D9. Error codes

| Decision | Reason | Lands in | Affects |
|---|---|---|---|
| **ACCEPTED.** `E-LLM-001` (unreachable, retryable), `002` (timeout, retryable), `003` (model missing), `004` (schema invalid after one re-ask), `005` (over budget), `006` (empty output), `007` (input too long) — `003`-`007` non-retryable. `E-POL-001` (invalid file) .. `008` (bad section), all non-retryable. Nominal HTTP: `E-LLM-001` 503, `002` 504, `003`-`007` 500; all `E-POL-*` 500 — none ever raised over HTTP, catalogue completeness only. Mirrored mechanically in `api/errors.py`/`api/schemas.py` (placeholder wording, flagged for Rishith). | Saket's own `llm/draft_types.py` already defines the retryable split; `E-POL-*` codes are all raised by the policy loader/engine at build/evaluate time, never over HTTP. | `errors.py`, `api/errors.py`, `api/schemas.py` | `test_t_api_28`/`test_t_api_29` (catalogue-mirroring invariants, unchanged mechanism) |

## D10. Interface needs relayed

| Decision | Reason | Lands in | Affects |
|---|---|---|---|
| **ACCEPTED.** `INFLOW_CONCENTRATION` added to `METRIC_CODES` (RATIO; UNKNOWN until Sathwik implements it, Week 2). `BOUNCE_COUNT` stays the RANGE count over the whole statement window (no separate 6-month fact) — Saket rewords POL-BNC-001's description to say "in the statement window"; `MONTHS_COVERED` below 6 is already raised by the Challenger as missing months (`CHK_MISSING_MONTHS`). Risk grade reads through the existing `CaseReader.get_risk_assessment`. Checked source fields for `SECTOR_CODE`/`BUSINESS_AGE_MONTHS`/`BUREAU_SCORE`/`BUREAU_AGE_DAYS`: `BUREAU_SCORE` = `BureauReport.bureau_score` (exists); `BUREAU_AGE_DAYS` is derived from `BureauReport.report_date` vs `ctx.clock` (exists, no new field); `BUSINESS_AGE_MONTHS` is derived from `UdyamRecord.date_of_incorporation` vs `ctx.clock`, same pattern as decision A8 (exists, no new field); `SECTOR_CODE` had no source field — added `UdyamRecord.nic_code: str \| None = None` (optional, `None` means not stated, never guessed; covered automatically by the existing `field_ev_ids`-key validator). `DSCR_PROFORMA`: already decided under A5/A12/A18, nothing added. | Minimal, targeted gap-fill — only `SECTOR_CODE` had no home anywhere. | `codes.py`, `parsed.py` | Hansika's Udyam parser (fills `nic_code`, Week 2) |

## D11. Config

| Decision | Reason | Lands in | Affects |
|---|---|---|---|
| **ACCEPTED WITH EDITS.** `config/app.yaml` gains `cam.max_deleted_ratio_pct: 20`, `cam.max_sentence_chars: 600`, `challenger.near_limit_pct: 10`, all commented as provisional starting values. `challenger.stale_bureau_days` NOT added: `POL-BUR-002` in the policy file is the single source for that limit, read from the bundle. No app.yaml-key-presence test exists in the repo to extend. `llm.models` NOT added (Week 3). | A duplicated limit in two places (config and policy file) invites drift; the policy file already owns it. | `config/app.yaml` | None (no existing config-schema test touches these keys) |

## D12. CaseReader additions

| Decision | Reason | Lands in | Affects |
|---|---|---|---|
| **ACCEPTED.** `CaseReader` gains `policy_results()`, `proposals()`, `cam_versions()` (current run only). Implemented in `store/case_reader.py` over `store/repos/policy_results.list_policy_results` (existing) and two new repo functions, `proposals.list_proposals`/`cam_versions.list_cam_versions` (same style as the existing `latest_*` functions, added since only a single-row read existed before). | CAM Writer needs policy and proposal claims; the post-CAM Challenger needs prior CAM versions. | `ports.py`, `store/case_reader.py`, `store/repos/proposals.py`, `store/repos/cam_versions.py` | `tests/contracts/test_ports.py` (fake `CaseReader` needs the three new methods), `tests/store/test_case_reader.py` |

## Not now

Request 2 (pin the Ollama image) waits for Saket's spike. Request 3 (`extra_hosts`) is not
needed. Item 4's finding-code meta details beyond D4 are not needed.

## Config amendment B.1/B.2 (from CCR-001 Addendum B, decided 3 Dec 2026)

Unrelated to CCR-002 itself — carried here because it landed the same day. Hansika's spike S1
measured a legitimate A4 600 dpi RGB page image at 104,410,404 bytes, only 0.4% under the
0.2.3 `ingestion.max_decompressed_stream_bytes` cap of 100 MB (104857600); a 1 GiB decompression
bomb already crashes `pypdfium2` under the existing 2 GiB child-process memory limit regardless
of this cap. **B.1:** `max_decompressed_stream_bytes` raised to 134217728 (128 MiB), still
`# provisional`. **B.2:** `max_pdf_objects` unchanged at 200000, still `# provisional`. Grep
confirmed no test pins the old literal `104857600`. See `0.2.4-checklist.md` row D11b and
`0.2.3-checklist.md` item 16 (annotated as superseded).
