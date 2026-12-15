# W3-RS-03 upload screen: browser run (STUB client)

DEV ONLY demo stack (SETUP section 7, `SAAKSHYA_DEMO_DATA=1`), synthetic data. Driver:
`spikes/rishith/browser_run_w3_upload.ps1` (headless Chrome over the DevTools protocol). The one-time dev password is
read from the API container log at run time and is in no file here.

**The screen runs on its STUB client.** No upload service is connected yet (Hansika's W3-HK-02 ports), so the screen
uses an in-browser stand-in (`web/src/upload/uploadClient.ts`). It checks chunk and file hashes, the size, the `%PDF-`
start and a password-protected file, and answers with the service's codes. But it stores nothing, sends nothing to the
server and cannot open an encrypted file. The screen says STUB in words. The files used here are two small hand-made
PDFs written at run time and deleted afterwards, not real documents. The wrong passwords are random GUIDs made at run
time.

| File | What it shows |
|---|---|
| `UP-01-uploaded.png` | officer1 opens "Upload documents" from CASE-A001, picks "Udyam certificate" and a PDF; the result: 2 pages and a `STUB-DOC-` id. No file name on screen |
| `UP-02-password-prompt.png` | a PDF marked as password-protected: the prompt, the hidden field and "Wrong passwords so far: 0 of 3. 3 attempts left." |
| `UP-03-attempts-used-up.png` | after three wrong passwords: "Too many wrong passwords for this file." (E-UPL-009) and no more password field |
| `run_log.txt` | every check of the run; last line `RESULT: upload screen passed on the STUB client` |

Not shown in the browser:
- an accepted password and the other refusals (not a PDF, too large, hash mismatch, chunk conflict). These are covered by vitest T-UI-48..55.
- the analyst view (no form): vitest T-UI-52.
- the real upload router. It answers 503 E-SYS-002 in dev mode, because no upload service is configured yet.
