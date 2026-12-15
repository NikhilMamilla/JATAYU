# R-HK-13: what says who holds an account on the live path

Owner: Hansika. For Nikhil's ruling, Thu 17 Dec 2026. Status: PROPOSAL, nothing in this note is built.

## The gap

Today a bank statement PDF cannot be ingested live. The worker has no source for `account_holder_key`,
`holder_role`, `account_type` and `account_no_hash`, so it fails closed: the document gets `E-ING-010` and the case
stops at NEEDS_DOCS (`NoStatementContexts`, tested by T-WIR-04 and T-WIR-11). The stop-gap table
(`StatementContextTable`, STUB) keys on an account number printed in the uploaded file, so the document would choose
its own role; it is for fixtures and tests only and is never wired into a live path (T-WIR-11 checks that the live
`main()` does not even import it).

## Option A: the officer states it at upload (recommended)

The create-upload request gets two officer-chosen fields: the role (APPLICANT, RELATED_ENTITY, GUARANTOR, OTHER) and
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

## One decision inside Option A: `account_no_hash` (INTERIM)

`StatementContext` needs a lowercase SHA-256 `account_no_hash`, and the HMAC scheme (the J2 gate) does not exist yet.
Proposal: an **INTERIM** value, the SHA-256 of the case id plus the masked account number the statement prints
(`XXXXXXXX1234`). Conditions, all to be written where it is built and where it is stored:
1. It is named INTERIM everywhere: in the code (`INTERIM_ACCOUNT_HASH`), in its docstring, in `STATUS.md`, and in the
   test that pins it.
2. It is never a secret and never an identity. A masked account has few digits, so anyone can recompute it; nothing may
   rely on it staying hidden, and nothing may use it to decide that two people are the same person.
3. It is replaced, not migrated around, when the HMAC scheme exists; a test fails the build if the HMAC scheme lands and
   the interim function is still called.

## What I need from you

1. Option A or B.
2. Whether the INTERIM `account_no_hash` above is acceptable on those three conditions.
3. That the API field and the two dropdowns are Rishith's.

If A, I start migration 0007 after the two wiring PRs merge, and the demo path then needs nothing seeded.
