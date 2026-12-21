# Plan: what the officer states about a bank statement (upload screen, R-HK-13)

Owner: Rishith. Written Mon 21 Dec 2026. **Status: PLANNED.** Nothing here is built. The upload API has no field for these values
until Hansika's PR-B merges (due Wed 23 Dec 12:00). If it is not merged by then, this stays PLANNED and the demo stays on seeded
documents (decision 63).

## The fields
They appear only when the document is "Bank statement". The rules are the server's (`BankSlot.parse` in
`src/saakshya/ingestion/slots.py`); the screen repeats them only to help, and the server decides.

| Field | Control | Values or rule | Start value |
|---|---|---|---|
| Whose account | dropdown | APPLICANT, PROMOTER, RELATED_ENTITY, OTHER | "Choose…": never a default, the officer must state it |
| Account type | dropdown | CURRENT, SAVINGS, CC, OD, OTHER | "Choose…" |
| Account holder | text | 1 to 100 printable ASCII characters, not only spaces | empty |
| Bank IFSC | text | four letters, a zero, six letters or digits; typed letters are shown in upper case | empty |

## Component
- A new `BankSlotFields` in `web/src/pages/`, controlled by `UploadForm`: values in, changes out, no request of its own.
- A pure function `slotProblems(values)` gives one message per wrong field. Upload stays disabled while there is one.
- `runUpload` and `createUpload` take the slot as an optional value and send it only for a bank statement.
- Option values come from the generated `schema.d.ts`, so a value the API does not know fails the typecheck.
- Labels are tied to their fields, and each message is linked with `aria-describedby`.
- The holder and the IFSC stay in the form's state: not in the URL, browser storage or a log. "Upload another document" clears them.
- The STUB client accepts the same value and stores nothing.

## Tests, written first when PR-B is merged
| Id | Checks |
|---|---|
| T-UI-64 | the four fields show for "Bank statement" and for no other document; changing the document removes them |
| T-UI-65 | nothing is chosen at the start; Upload is disabled until all four are valid; one case for each field left empty |
| T-UI-66 | IFSC: a valid one passes; a wrong length, no zero in fifth place, and a digit in the first four are refused; lower case is sent in upper case |
| T-UI-67 | holder: spaces only, 101 characters, a tab, a zero-width character and a look-alike letter are refused; 100 characters pass |
| T-UI-68 | the create request carries exactly the four values for a bank statement, and no slot key for any other document |
| T-UI-69 | E-API-002 for a slot field shows next to that field, keeps what was typed, and sends nothing more |
| T-UI-70 | after "Upload another document" the fields are empty; the holder and IFSC are never in a URL or browser storage |
| T-UI-71 | the note on the screen matches what the worker does after PR-B |

Then one browser run: upload a synthetic bank statement with its slot, let the real worker run, and record what it does with it.

## To settle with Hansika when PR-B opens
1. The field names, and whether they sit in one `bank_slot` object.
2. Is the slot required for a BANK_STATEMENT, and refused for any other document?
3. The same file uploaded again with different values: the table keeps the first row, so what does the answer say? The officer must
   not think that the new values were saved.
4. Does E-API-002 name the wrong field in `details.fields`, without the typed value?
