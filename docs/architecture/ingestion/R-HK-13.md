# R-HK-13: what says who holds an account on the live path

Owner: Hansika. Written for Nikhil's ruling, Thu 17 Dec 2026.

**Decided Tue 15 Dec 2026: Option A, INTERIM hash with four conditions.** Status: the slot, the INTERIM hash, migration 0007 and the `E-ING-012` account conflict rule are merged (#270) and WORKING in tests; the live path is WORKING and merged (PR-B, #362, Tue 22 Dec): PR-B added the optional `bank_slot` to the create-upload request, saves it in `document_slots`, makes the live worker read it, and refuses a statement whose period overlaps one in the same slot with `E-ING-012` (decision 61). A bank statement uploaded without a slot still fails closed (`E-ING-010`). The holder is the label the officer types, upper-cased as every holder key is; it is not looked up from the case applicant. The API field names (`bank_slot`: role, account_type, holder, bank_ifsc) are in the PR-B text; the dropdowns are Rishith's, PLANNED.

## The gap

Today a bank statement PDF cannot be ingested live. The worker has no source for `account_holder_key`,
`holder_role`, `account_type` and `account_no_hash`, so it fails closed: the document gets `E-ING-010` and the case
stops at NEEDS_DOCS (`NoStatementContexts`, tested by T-WIR-04 and T-WIR-11). The stop-gap table
(`StatementContextTable`, STUB) keys on an account number printed in the uploaded file, so the document would choose
its own role; it is for fixtures and tests only and is never wired into a live path (T-WIR-11 checks that the live
`main()` does not even import it).

## Option A: the officer states it at upload (recommended)

The create-upload request gets two officer-chosen fields: the role (APPLICANT, PROMOTER, RELATED_ENTITY, OTHER, the contract's values) and
the account type. The holder key is the case's applicant for APPLICANT; for the other roles the officer types a party
label (ASCII, length-limited). These travel in the API request and the upload session payload I already store, and are
copied to one small table keyed by document (migration 0007), which a `StatementContextProvider` reads. No contract
changes: `StatementContext` is ingestion's own type and the frozen `UploadSession` and `Document` are untouched.

- Cost: about 0.6 day mine (table, provider, tests); 0.25 day Rishith (the API field); 0.5 day Rishith (two
  dropdowns on the upload screen).
- It matches R-HK-06 (a) and the design note ("the officer's upload slot"), and the officer, not the file, decides the
  role, which is the property the table lacks.
- The slot is the same one that decides the document type today, so the Week 3 classifier (W3-HK-03) can still raise
  `DOC_TYPE_UNCERTAIN` when the file disagrees with it.

## Option B: take the holder from the Udyam and loan-application parsers (not recommended)

Those parsers read the applicant's name, PAN and GSTIN from documents. That can identify the applicant's account only
if the statement prints a matching name, and it can never give the role of a related entity (scenario B's other two
accounts). It lets a document decide its own role, the same problem as the table, and it makes ingestion order matter
(the application would have to be parsed before the statement).

## `account_no_hash` (INTERIM): the four conditions

`StatementContext` needs a lowercase SHA-256 `account_no_hash`, and the HMAC scheme (the J2 gate) does not exist yet.
The value is an **INTERIM** hash of the case id, the bank identifier, the holder key and the masked account number the
statement prints (`XXXXXXXX1234`), joined with a separator that cannot occur in any of them. Conditions, all written
where it is built and where it is stored:
1. It is named INTERIM everywhere: in the code (`INTERIM_ACCOUNT_HASH`), in its docstring, in `STATUS.md`, and in the
   test that pins it.
2. It is never a secret and never an identity. A masked account has few digits, so anyone can recompute it; nothing may
   rely on it staying hidden, and nothing may use it to decide that two people are the same person.
3. It is replaced, not migrated around, when the HMAC scheme exists; a test fails the build if the HMAC scheme lands and
   the interim function is still called.
4. **What the hash can and cannot tell apart.** A masked account shows only its last four digits, so the bank
   identifier and the holder key are part of the hash input, with the case id: two accounts that differ in any of
   case, bank, holder key or last four digits get different hashes. Two accounts that share the case, the bank, the
   holder key, the account type and the last four digits are **one account** to this hash; it cannot tell them apart and
   does not try (the last-four collision is a documented limit, not a guarantee). If two documents in one case give
   the same hash with a different holder key or a different account type, the second is refused, failing closed with
   `E-ING-012` (`ingest.account_conflict`, 422, not retryable; added by contract change request R-HK-14, Nikhil's side),
   and an `EXTRACTION_FAILED` issue; nothing is written for it. With the same holder key and type the second document is
   taken as another statement of the same account. `E-ING-009` is not used: it means one document contradicts itself,
   and the officer would see the wrong message for a collision between two documents. (`E-ING-011` is already taken, by
   `ingest.unreadable_text`.) The code's detail text comes from a fixed word set: no account digits and no holder name,
   only the kind of conflict ("same account, different holder", "same account, different type").

**Where the bank identifier comes from (a point to confirm).** The decision says "printed bank name or IFSC". Checked
today: the bank parser reads no bank name or IFSC and the synthetic statement renderer does not print one
(`BankStatement.bank_name` is not filled). So the first cut takes the IFSC the officer states at upload, validated as
`[A-Z]{4}0[A-Z0-9]{6}` (a third field next to role and account type, one more input for Rishith's screen). Printing a bank
identifier on the synthetic statement and reading it back, to cross-check what the officer stated, is a later hardening
item (about 0.5 day, renderer and parser both mine).

**Tests (both required):**
- two accounts in one case that print the same last four digits but differ in bank or holder key get two different hashes,
  and both statements are ingested;
- a forced collision (same hash, different holder key; and same hash, different account type) refuses the second document
  with `E-ING-012`, writes nothing for it, and leaves the first untouched; its message carries no account digit and
  no holder name.

## Scope of migration 0007

One small table keyed by document: `document_slots(doc_id, case_id, role, account_type, holder_key, bank_ifsc)`, written
when the upload is finalised from the fields the officer sent, read by a `StatementContextProvider`. No contract change:
`StatementContext` is ingestion's own type, and the frozen `UploadSession` and `Document` are untouched.
