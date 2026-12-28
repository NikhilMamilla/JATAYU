# CCR-012: the person who opened a case cannot approve it
Requested by: Nikhil   Date: Sun 27 Dec 2026   Needed by: Mon 28 Dec 2026

Status: **ACCEPTED by Nikhil on 27 Dec 2026**, for this one code only.

## What changes in contracts
One new entry in `ERROR_CATALOGUE` (`src/saakshya/contracts/errors.py`):

| Code | HTTP status | Try again | Message key |
|---|---|---|---|
| `E-DEC-008` | 403 | no | `decision.creator_cannot_approve` |

`CONTRACT_VERSION` goes from 1.6.0 to 1.7.0. No field, enum, default or existing code changes, so every stored record and every audit hash stays valid.

What the screen says: "The officer who opened this case cannot approve it. Another officer must approve it."

## Why
Today one officer can open a case and approve it alone. A bank does not allow that: two people must have looked. `E-DEC-003` means "only an officer or an admin may decide". That is the wrong reason here, because this person is an officer and may still reject the case or send it back.

## The rule
- It is checked in `store/decisions.py` (`finalize_decision`), in the same transaction as the decision, after the role, the idempotency key and the freshness checks, and only for APPROVE. It comes before the objections and the policy rules.
- The person who opened the case is `cases.created_by`. An admin who opened a case cannot approve it either.
- Reject and Send back stay allowed for the person who opened the case.
- A refusal is written to the audit trail as `DECISION_REFUSED` with `E-DEC-008`. The case keeps waiting for a decision, and no ledger draft is written.

## Who else is affected
- Rishith (API and web): the list of codes in `api/schemas.py`, the generated API files, the message in `web/src/errors.ts`, the Approve button, the same rule in `DevServices`, and a second demo officer.
- Demo: a case that `officer1` opens on the screen needs `officer2` to approve it. The ready-made cases are opened by `demo-setup`, so `officer1` can still approve them.

## Not covered
- PLANNED: the person who answered an objection can still approve the case.
- One person who has two accounts is not found.

## Tests
`tests/store/test_maker_checker.py` and `tests/api/test_maker_checker.py`: the person who opened the case is refused and one refusal is recorded; another officer can approve; an admin who opened the case is refused; the same person can reject and send back; a new idempotency key does not get around it.

## Nikhil's decision (accepted / changed / rejected) and date
Accepted on Sun 27 Dec 2026, as proposed.
