# W3-RS-04 audit viewer, browser run Tue 15 Dec 2026 (synthetic data, DEV ONLY demo stack)

Script `spikes/rishith/browser_run_w3_audit.ps1`. Headless Chrome 158 over the DevTools protocol, on the dev stack with
demo data (SETUP section 7), API freshly started. The one-time dev passwords were read from the API container at run
time and are in no file, screenshot or log here (checked: no password text in any file of this folder). Every check is
in `run_log.txt`: `RESULT: audit viewer passed`.

| Screenshot | What it shows |
|---|---|
| `AU-01-admin-audit-trail.png` | admin1: the audit trail, newest first, each action in words, a short hash per event |
| `AU-02-admin-chain-verified.png` | admin1 pressed "Verify the hash chain": "Chain intact: 1 event checked, each hash links to the one before it." The check is recorded and shows as the newest event, "Audit chain checked" |
| `AU-03-officer-audit-trail.png` | officer1: the same list, with no chain check (the server allows the check for admins only) |

**What is not shown here:**
- A broken chain: it cannot be produced on the running demo stack without editing stored data. The screen's wording for
  it ("Chain broken at event #N ...", shown as an alert) is covered by vitest T-UI-38.
- The audit trail of a real-store case: same screen, same endpoints; not run in the browser here.
- Analysts: the link is not shown to them and the page says their role does not allow it; the server refuses the read
  with E-AUTH-003. Not run in the browser here.

## Run on `integration` (Mon 21 Dec 2026, 05:14 UTC)
The same script passed on `integration` `65f2065`, DEV ONLY demo data: `run_log_integration.txt`. The screenshots here are still from the earlier run.
