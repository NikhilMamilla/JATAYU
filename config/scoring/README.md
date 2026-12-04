# config/scoring (owner: Rishith)
`scorecard_v1.yaml` is the **synthetic** Credit-Risk scorecard for the Saakshya PoC. Not a real institution's model.
Design and reasons: `docs/architecture/scoring/scorecard_design.md`.

## How to edit
1. Change bands, points or cut-offs in the YAML. Keep these rules (the loader refuses the file otherwise):
   - no floating-point numbers: write ratios as quoted decimals with at most 4 places, e.g. `"1.25"`; money in integer paise;
   - bands are `[from, to)`: first `from: null`, last `to: null`, each `to` equals the next `from`;
   - points never exceed `max_points`, one band reaches it, and "higher/lower is better" factors stay monotonic;
   - each card's `max_points` add up to exactly 100; no duplicate keys; `synthetic: true` stays.
2. Bump `version` (semver). The scorecard **hash** changes with any number, so cases scored with the old file keep their
   old hash and are never silently re-graded.
3. Validate and test:
   ```bash
   make test-module M=scoring
   docker compose -f docker/docker-compose.yml run --rm dev python spikes/rishith/r4_scorecard_sanity.py
   ```
   The second command prints the 12 sanity profiles; check the grade spread still makes sense.

## How validation works
`saakshya.kernel.scoring.load_scorecard_from_text(text)` (pure: it receives text, never a path):
1. size (64 KB max) and emptiness checks;
2. a strict YAML loader (`safe_yaml.py`): SafeLoader plus refusal of duplicate keys, floats, dates and tags;
3. pydantic models (`schema.py`) with every structural rule above;
4. sha256 hash of the canonical JSON of the validated model.
Any problem raises `ScorecardInvalid` listing each location and reason; the Credit-Risk worker must then refuse to run.
