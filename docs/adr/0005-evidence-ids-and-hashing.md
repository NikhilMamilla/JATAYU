# ADR 0005: Evidence ids and hashing

Status: **proposed** (Rishith, Tue 15 Dec 2026, R-NK-02 / W2-RS-07). This records rules that are already in
the code and tested; it adds no new behaviour. Nikhil accepts or amends it.

## Context

"No credit decision without evidence" only holds if every fact and every claim points at a place in a
document, and if nobody can quietly change a stored record. Two mechanisms carry that: evidence ids (where a
fact came from) and hashes (whether a document, a policy, a scorecard, a proposal, a CAM or the audit log is
the one that was used). Both grew over Weeks 1 and 2 across `contracts/`, `ingestion/`, `kernel/` and
`store/`. This ADR writes the rules down in one place so a new parser, agent or screen follows them without
reading all of that code.

## Decision

### 1. Evidence ids

- Format: `ev:{doc_short}:{kind}:p{page:03d}:r{row:03d}`, for example `ev:3FA9C2:F:p001:r004`.
  `doc_short` is the first 6 hex characters of the document's SHA-256, upper case.
- Kinds: `T` transaction, `R` other table row, `F` field, `P` page, `S` scan signal.
- Pages are 1-based physical pages. Page 0 is only for whole-document evidence (metadata, revisions, an
  embedded file).
- Rows: `P` is always row 0. `T`, `R`, `F` and `S` rows are 1-based ordinals on their page (CCR-001 item 12a).
  A `T` or `R` ordinal restarts on every page.
- An id is built **only** by `contracts.ids.make_ev_id` (it checks the hash, the kind and the 0..999
  ranges), and inside ingestion only through `ingestion/evidence_builder.py`, which adds the row rules
  above. Nobody formats an id by hand. `contracts.ids.parse_ev_id` is the only parser.
- Ids are deterministic: the same document bytes, page and row always give the same id, so a re-run writes
  the same ids and a replay adds no rows.
- A field's id goes into the parsed model's `field_ev_ids` under the model's own field name (the contract
  validator refuses any other key). A field that the document does not print has no id and stays `None`.
- A field line takes its ordinal whether or not its value is used, so a refused value never moves another
  field's id (the W3-RS-07 parsers).

### 2. Hashes

One canonical form everywhere a structure is hashed:
`sha256(utf8(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)))`, lower-case hex.
Decimals are written as normalised strings, never floats.

| What | How | Where | Why |
|---|---|---|---|
| Document identity | SHA-256 of the file bytes, 64 lower-case hex | `ingestion/validate/hashing.py::sha256_hex`, `Document.sha256` | the content is the identity; a case plus hash is unique |
| Upload chunk | SHA-256 compared in constant time, ASCII hex only | `hashing.py::verify_chunk` | a look-alike digit or a wrong length is a mismatch, never an error |
| Audit chain | `sha256(utf8((prev_hash or "") + canonical(event_fields)))`; the first event has `prev_hash = None` | `contracts/audit.py::compute_audit_hash`, `store/audit_chain.py` | changing or deleting any event breaks every later link; frozen by a golden test |
| Policy bundle | canonical JSON of the validated bundle, without its own `policy_hash` | `kernel/policy/hash.py` | comments, key order and whitespace do not change it; any rule or threshold does |
| Scorecard | canonical JSON of the validated scorecard (aliases as in YAML) | `kernel/scoring/hashing.py` | a case pins the hash (D14), so a changed scorecard never re-grades an old case |
| Proposal and CAM | canonical JSON of the model, without its own hash field | `contracts/proposal.py::compute_proposal_hash`, `contracts/cam.py::compute_cam_hash` | a decision carries both hashes; a stale one is refused (E-DEC-001) |
| Claim id | `CLAIM-` plus the first 16 hex of the canonical hash of case, run, code, sorted params and sorted evidence ids | `contracts/ids.py::make_claim_id` | the same claim always gets the same id, whatever the order of its inputs |

### 3. What is not hashed here

- Account numbers: `account_no_hash` is produced by the caller. No parser or agent hashes a real number. It
  must become an HMAC with a deployment secret before any real account data (DECISIONS_LOG 38, gate J2).
- Passwords are a separate concern (`api/auth.py`), outside this ADR.

## Consequences

- A new parser cites a fact with the shared builder and nothing else; its tests compare ids with the
  renderer's ground truth (page and ordinal), not with hard-coded strings.
- Any change to a canonical form changes stored hashes. Such a change needs a contract change request and a
  migration note; the golden tests (audit hash, policy hash, scorecard hash) fail first.
- Risk, open: `doc_short` is 24 bits. Two different documents in one case could share it in principle; no
  test covers that collision today. If it matters before Week 4, the fix is a contract change (a longer
  `doc_short`), not a parser-side workaround.
- Evidence ids say where a fact was printed, not that the fact is true: a same-author synthetic renderer and
  parser prove "works on our layouts", nothing more.
