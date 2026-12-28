# Saakshya web UI design note (v1, Tue 1 Dec 2026)
Owner: Rishith. Code: `web/`. The UI is what the credit officer and the judges see; it must never make an unsafe action easy,
and it must show the officer exactly what they are approving. **The server decides; the UI never relies on its own checks.**

> **Look of the app (decided Wed 23 Dec 2026).** Colours, fonts, sizes, icons, parts, screens and the light and dark themes are defined in `docs/architecture/web/Saakshya_UI_Design_Guide_v2.pdf`. The behaviour rules in this note (R1 to R12) still apply.

## 1. Screens and navigation
```
/login ──(signed in)──> /cases ──(click a case)──> /cases/:caseId ──(Week 2/3)──> decision panel on the same page
   ^                       |                            |
   └──── sign out / session expired (E-AUTH-002/004) ───┘
```
| # | Screen | Week 1 (built) | Later |
|---|---|---|---|
| 1 | **Login** | username/password form, error with code, redirect back to where the user was going | - |
| 2 | **Case list and status** | table (case, applicant (synthetic), status chip, requested amount, updated), loading / error / empty states | status filter, paging controls |
| 2a | **Upload** (W3-RS-03, `/cases/{id}/upload`, linked from the case page for officers and admins) | one PDF per upload into a document slot: SHA-256 of the file and of each chunk, chunks sent in order with progress, finalise; password prompt with the screen's own count of wrong passwords (3, then E-UPL-009 ends it); field cleared after each try; refusals in words with their code; an analyst sees why there is no form. **Runs on the upload API** (T-UI-60 to T-UI-63); without an upload service the API answers 503 and the screen shows it, never a stand-in. The STUB client (`web/src/upload/uploadClient.ts`) runs only with `VITE_UPLOAD_BACKEND=stub` and says STUB on screen. The screen says that the analysis cannot read uploaded documents yet | bank statement slot fields: role, account type, holder, IFSC (R-HK-13; the API has no field for them yet, `REQUESTS_TO_NIKHIL.md` #9; plan in `slot_fields_plan.md`); resumable upload (P2); the OCR wording (the upload answer carries no page confidence) |
| 2b | **Case detail** | status header + timeline, "Run the analysis again" (enabled only from INTERRUPTED and AGENT_FAILED; INTERRUPTED has its own amber style and never shows the decision panel), read-only review-packet summary (binding values, proposal, blocking summary, objections, CAM sentences with evidence chips), evidence panel | live status polling while QUEUED or RUNNING (contract statuses since 3 Dec) |
| 3 | **Evidence and CAM viewer** | evidence panel opened from an evidence chip (W3-RS-02): one row from `GET /cases/{case_id}/evidence/{ev_id}` (document, page and row, kind, how it was read, confidence as a plain number, run, excerpt as plain text); loading, not-in-this-case (404), error and retry states | full CAM view; the page image around the excerpt |
| 4 | **Review and decision** | rules below; reusable safety parts built and tested (`useIdempotencyKey`, `SubmitOnceButton`) | Week 2/3 |
Always visible on every screen: the **note under the menu** that the demo businesses are made up and a person makes every decision (since 24 December; before, a strip above the menu) and the footer line showing whether the API is reachable (proves the proxy path at checkpoint 1).
Cut order if short of time: polish, audit viewer, evidence side panel. **Never cut**: upload/status, CAM view, approve/reject.

## 2. State management
Plain React state and context only (no Redux or other state library). `AuthContext` holds the session and the single `ApiClient`;
pages fetch their own data in `useEffect` with an `active` flag so a late answer for a page the user left is ignored.
Every page has explicit `loading`, `error` and `ready` states (a discriminated union), so an error can never look like an empty list.

## 3. Token handling (decision)
**Decision:** the token is held in memory and mirrored to `sessionStorage` (key `saakshya.session`, with its expiry) so a page refresh
keeps the session for that tab only; it is never put in a URL, `localStorage` or a cookie, and it is dropped on sign-out, on expiry,
and on any `E-AUTH-002`/`E-AUTH-004` from the API.
**Trade-off understood:** any script running in the page could read `sessionStorage` (XSS). Mitigations: no third-party scripts,
fonts or CDNs; React text rendering only (no `dangerouslySetInnerHTML` anywhere); document text treated as untrusted; a strict
`Content-Security-Policy` when the UI is served statically (PLANNED; Vite dev mode needs inline scripts for hot reload).
**Stage 3 alternative:** an httpOnly, SameSite=Strict cookie set by the API, plus CSRF protection.

## 4. Error handling pattern
- `ApiClient` turns every failure into one `ApiError` (`code`, `status`, `retryable`, `requestId`, `details`).
- `web/src/errors.ts` maps every code to a friendly sentence. The API's codes come from the **generated enum**, and the table is a
  `Record<code, string>`, so the TypeScript build fails if the API adds a code without a message.
- The officer always sees the friendly message **and** the code and request id (for support), in an `role="alert"` region.
- Two client-only codes: `E-NET-001` (API unreachable) and `E-NET-002` (unexpected answer, e.g. a proxy error page).
- The client **never retries** automatically. A retry is a user action and, for writes, reuses the same idempotency key.

## 5. Decision screen rules (to build in Week 2/3; written now so Week 2 is wiring, not design)
1. Show the four **binding values** the decision will carry: `case_version`, `run_no`, and short forms of `proposal_hash` and
   `cam_hash` (first 8 and last 4 hex characters), exactly as in the review packet the officer is looking at.
2. List **every objection** with its class (HARD / OVERRIDABLE), severity and status, as words (colour is never the only signal).
3. For each **OPEN OVERRIDABLE** objection show a required text box (at least 10 characters) and an "Answer objection" button.
   HARD objections show no answer box and the text "Can only lead to reject or send back".
4. **Disable "Sign and approve" for the person who opened the case (E-DEC-008) and while the packet's `blocking.blocked` is true, but never rely on it**: the server decides and
   its error is shown (E-DEC-002 with the counts). Exception, added after the browser run on 7 Dec: once an objection has been
   answered on this screen and no objection on it is still OPEN, Approve is enabled. "Blocked" means an OPEN rule objection
   (API `BlockingSummary`), and the answers are the server's own replies. The screen still carries the old binding values,
   so the server refuses them with E-DEC-001 and the stale-screen flow (rule 7) follows. Tests: T-UI-32 and T-UI-33.
5. **One idempotency key per decision attempt** (`useIdempotencyKey`): generated when the officer opens the decision panel, reused
   on every retry of that attempt (network error, timeout), replaced only after a success or when the officer starts over.
6. **Single submit** (`SubmitOnceButton`, R-UI-02): the button disables on the first click until the request settles.
7. After **E-DEC-001** (stale): automatically reload the review packet, show what changed (which of the four values, using the
   error's `details.fields`), reset the idempotency key, and ask the officer to review again. Never resubmit automatically.
8. Reject and Send back require a written reason (the server also enforces it). **Approve also requires a reason when
   any OVERRIDABLE objection on the case was answered** (contracts 0.2.2, E-DEC-007); a failing or unknown HARD policy
   rule makes approval impossible (E-DEC-006), so the screen offers only Reject / Send back and says why.
9. Wording: "Sign and approve", "Reject", "Send back", and "Sanction (draft)" for the result. **Never** any word that suggests
   moving money (a web test scans `web/src` for it, T-UI-14).
10. **Provenance:** every CAM sentence shows its evidence chips (`ev:...`); clicking opens the evidence panel (W3-RS-02,
    read from the case's own evidence route, ruled Tue 15 Dec). Sentences deleted for insufficient evidence are shown as such, not hidden.
11. All document-derived text is rendered as plain text (T-UI-12 proves `<script>`/`<img onerror>` text stays text).
12. The officer's identity is never sent: the API takes it from the token.
13. Every signed-in screen says that the businesses are made up and that some cases were loaded as data, not uploaded
    (decisions 63 and 94; T-UI-59). The upload screen says which uploaded files the analysis reads (T-UI-60, T-UI-71).

14. **Approve asks once more** (decision 94): the button opens a question with the business, the amount and the time; only
    "Yes, sign and approve" sends the request. Delete case asks the same way. The safe answer has the focus and Escape means no.
15. The chips say what a class means for the officer: HARD is "Blocks the loan", OVERRIDABLE is "Needs an answer". Rule and
    finding codes are shown as words; the code stays small beside them or in the Rules tab.

16. **The name on the printed memo** comes from the stored decision only: username, role and time, and the first 8 characters
    of the memo hash when the packet belongs to the decided run. It is a record inside this app, not a legal signature.
17. **Ready reasons** fill the reason box on a click and never by themselves. An Approve sentence is offered only when the
    packet shows that it is true (`web/src/lib/readyReasons.ts`).

**Built (W2-RS-03, Week 2):** `web/src/pages/DecisionPanel.tsx`, shown on the case page while the case awaits approval;
vitest T-UI-20..31 (`DecisionPanel.test.tsx`, one or more per rule). Browser run of the dev cases A, B, C: NOT RUN yet.
Choices made while building (open to review):
- After an objection is answered, the screen updates that objection but does **not** refresh the four binding values by
  itself: the officer reviewed those. Submitting then meets E-DEC-001 (the answer changed the case), and rule 7 applies.
- An idempotency key belongs to one request body: a retry of the same body (network error, E-NET-003) reuses it; a refusal,
  a success or a changed body (e.g. a reason added after E-DEC-007) starts a new attempt, so the server never sees one key
  with two bodies (E-DEC-004).
- Reject and Send back are disabled until the reason has 10 characters. For Approve after an answered objection the label
  says the reason is required, but the button is not disabled: the server's E-DEC-007 is the authority and is shown.
- No screen waits forever: every API call has a 30 s limit and then fails with the client code E-NET-003 (retryable;
  T-UI-16).

## 6. Accessibility basics (built; not yet checked with a screen reader or a contrast tool)
Semantic headings per page; every input has a `<label>`; visible focus ring (`:focus-visible`, 3 px); status chips carry words, not
just colour; text/background contrast from a dark-on-light palette; `aria-live` regions for loading, errors and the API status;
tables use `<caption>` and `scope="col"`; everything is reachable with the keyboard (native links and buttons only).

## 7. Money
`formatInr(paise)` is the only formatter: integer paise (string, safe number or bigint) to `₹12,34,567.89` with Indian grouping;
it throws on anything that is not an integer, so a float can never be silently rounded (T-UI-01, 27 cases). The UI computes no
financial figure.

## 8. Dev setup (decided by spike R2)
Vite listens on `0.0.0.0:5173` in the container (published to `127.0.0.1:5173`) and proxies `/api` to `VITE_API_PROXY_TARGET`
(`http://api:8000` in compose). File watching works through the bind mount **without polling** when the repo lives on the WSL2 Linux
filesystem; `VITE_USE_POLLING=1` is the switch for machines where it does not (e.g. a repo under `/mnt/c`). API types are generated
from the API's OpenAPI snapshot (`npm run gen:api`, spike R3). `npm run build` (review note R-2) type-checks and writes `web/dist/`
(git-ignored; checked 1 Dec: 32 modules, 273 kB JS); serving a static build is not part of Week 1.

## 9. Tests (vitest, `npm run test`)
T-UI-01 formatInr table; T-UI-02 error table complete; T-UI-03..08 client (token header only, envelope mapping, sign-out on expired
session, network/non-envelope errors, never retries, same-origin paths only); T-UI-09 protected routes and stored session;
T-UI-10 idempotency key reuse; T-UI-11 single submit; T-UI-12 untrusted text; T-UI-13 login page; T-UI-14 no disbursal wording;
T-UI-15 OCR confidence wording (section 10).

## 10. OCR confidence wording (decision, Fri 4 Dec 2026)
**Decision:** the `LOW_OCR_CONFIDENCE` finding's params are shown as plain facts, "Lowest page confidence: 74%" and "Pages flagged
for review: 2", followed by one neutral sentence: "A page can also be flagged when its dates or balances do not add up, whatever
its confidence." No label, tooltip or test name compares `min_confidence_pct` with a threshold ("below threshold", "too low" and
the like are not used). The wording lives in one function, `web/src/lib/ocrConfidence.ts`; T-UI-15 pins it and rejects
comparison words.
**Reason:** CCR-001 Addendum D.2 (decided 4 Dec, option (a), no contract change): a page flagged by the date or balance check is
counted in `pages_low` even when its OCR confidence is 70 or higher, so `min_confidence_pct` can be 70 or more while `pages_low`
is greater than zero. "Below threshold" next to it would then be false.
**Status:** the function and its test are built; no screen shows these values yet. The API's finding view carries no params today,
and the upload answer (`FinalisedView`: the document, `duplicate` and the session) carries no page confidence, so the upload
screen (W3-RS-03, Tue 15 Dec) has nothing to show with it. When an API answer carries these values, the screen uses this function.
