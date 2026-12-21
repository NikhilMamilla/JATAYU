# Seeded-documents note and evidence viewer in a browser, Mon 21 Dec 2026, 13:50 UTC (synthetic data)
Headless Chrome 159, API in store mode, web and API code of commit `bd74a0b`. CASE-RW-A is scenario A, seeded (not uploaded) and
completed by the real worker. Script: `spikes/rishith/browser_run_w3_seeded_note.ps1`; the seed script is in #301. No password
is in any file here.
- `SD-01-case-list.png`, `SD-03-upload.png`: the note "Demo path: the documents behind these cases are seeded synthetic test data,
  not uploaded files" (decision 63). It is not on the sign-in page. The upload screen also keeps its STUB note.
- `SD-02-evidence-from-the-store.png`: a chip opens the bank row stored for this case ("NEFT CR SALES INV ..."), read through
  `GET /cases/{case_id}/evidence/{ev_id}`. This is not the DEV ONLY placeholder text.
