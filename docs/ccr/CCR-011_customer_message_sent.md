# CCR-011: the audit trail records a message to the customer
Requested by: Nikhil   Date: Sat 26 Dec 2026   Needed by: Sat 26 Dec 2026

Status: **APPROVED by Nikhil on 26 Dec 2026**, for this one action only. It takes effect when the PR that carries it is merged.

## What changes in contracts
One new value in `AuditAction` (`src/saakshya/contracts/audit.py`): `CUSTOMER_MESSAGE_SENT`. No field, code, error or default changes, so every stored event and its hash stays valid.

## Why
An officer can now tell the customer the decision by e-mail. The audit trail must show that it was done, by whom and when.

## What the event holds
The officer, the case, the run and the message id in `subject_ref`. **No text and no address.** It is written in the same transaction that marks the message as sent, and only when the mail server took the mail. A mail that failed, or where nobody knows, has no such event.

## Who uses it
`store/customer_messages.py` writes it. The audit page shows it as "The customer was told".

## Tests
`tests/api/test_customer_message.py` (one event for one mail, none for a failure, no address and no text in it), `tests/contracts/snapshots/AuditEvent.json`.
