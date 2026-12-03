# config/policy: lending policy files

> **SYNTHETIC.** Every policy number quoted in this document (limits, thresholds, rates, tenures, ratios, day counts) is an invented value from `config/policy/lending_policy_v1.yaml`. It is not any real lender's policy. Policy limits are enforced in code; the LLM never overrides a HARD rule.

`lending_policy_v1.yaml` is a **synthetic** policy for the proof of concept. Every number is an
invented assumption, flagged `ASSUMPTION` in comments. It is not a real lender's policy.

## How it is used
1. At worker start the orchestrator reads the file as text and calls
   `saakshya.kernel.policy.load_policy_from_text(text)`. The kernel never reads files itself.
2. The loader validates the file. **An invalid file raises `PolicyInvalid` (E-POL-*) and the worker
   refuses to run.** There is no partial load.
3. The result is a `PolicyBundle` with a `policy_hash`. The hash is pinned per case, so a case is
   always judged against the policy version it started with.

## The hash
`policy_hash` = sha256 of the canonical JSON of the **validated bundle**, not of the file bytes.
Editing a comment, whitespace, key order or rule order does not change it. Changing any rule,
threshold, pricing or structuring value does.

## Editing rules
- Money is integer paise. Ratios are **strings** (`"1.25"`); YAML floats (`1.25`) are rejected.
- Quote words that YAML turns into booleans or dates (`"NO"`, `"2026-01-01"`).
- HARD rules must have `on_unknown: FAIL`: a missing fact blocks like a failure.
- Each rule needs `clause_ref` (like `POL-4.2`) and `rationale`.
- Two rules on one fact in the same direction are fine: both are judged, the stricter blocks.
  Rules that contradict each other (an empty allowed range) are rejected.
- No anchors, aliases, tags or duplicate keys. Maximum 256 KB and 200 rules.
- `stage: PROPOSAL` rules judge the structured proposal (amount, tenure); the default stage judges case facts.
- Policy never restates a detector tolerance: the bank-vs-GST rule reads a yes/no fact ("a mismatch finding of MEDIUM or higher exists"); the tolerance lives only in `config/app.yaml` `recon.tolerance_bp`.
- The HARD DSCR rule judges `DSCR_PROFORMA` (stage `PROPOSAL`), which Structuring computes; `DSCR_BANK_PROXY` can never satisfy it.
