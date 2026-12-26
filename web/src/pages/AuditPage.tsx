// Audit trail screen (W3-RS-04): the hash-chained audit log, newest first, and (admins only) the chain check.
// Reads GET /api/v1/audit (officers and admins) and GET /api/v1/audit/verify (admins). The server writes and
// verifies the chain; this screen only shows what it returns. Every string from the log is rendered as plain text.
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import type { AuditAction, AuditEventView, AuditListResponse, AuditVerifyResponse, ChainTrialView } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { BackLink } from "../components/BackLink";
import { ErrorNotice, shortHash, STATUS_LABELS } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { Loader } from "../ui";

/** What the screen needs from the API client (a fake in the tests). */
export interface AuditClient {
  listAudit(filter: { page?: number; pageSize?: number; caseId?: string }): Promise<AuditListResponse>;
  verifyAudit(): Promise<AuditVerifyResponse>;
  tryAudit?(seq?: number): Promise<ChainTrialView>;
}

export const PAGE_SIZE = 50;

/** Every action in words. A Record over the generated union, so a new action fails the typecheck until named here. */
export const ACTION_LABELS: Readonly<Record<AuditAction, string>> = {
  AUTH_LOGIN_SUCCEEDED: "Signed in",
  AUTH_LOGIN_FAILED: "Sign-in failed",
  AUTH_LOCKED_OUT: "Sign-in locked",
  AUTH_LOGOUT: "Signed out",
  CASE_CREATED: "Case created",
  RUN_STARTED: "Analysis queued",
  RUN_COMPLETED: "Analysis finished",
  RUN_FAILED: "Analysis failed",
  CASE_STATUS_CHANGED: "Case status changed",
  DOCUMENT_REGISTERED: "Document registered",
  LEDGER_DRAFT_CREATED: "Draft sanction record created",
  OBJECTION_ANSWERED: "Objection answered",
  DECISION_ACCEPTED: "Decision recorded",
  DECISION_REFUSED: "Decision refused",
  AUDIT_CHAIN_VERIFIED: "Audit chain checked",
  JOB_REQUEUED: "Analysis job requeued",
  JOB_ABANDONED: "Analysis job abandoned",
  DOCUMENT_REJECTED: "Document rejected",
  DOCUMENT_UNLOCK_FAILED: "Document unlock failed",
  DOCUMENT_INGESTED: "Document read",
  USER_CREATED: "User created",
  POLICY_RESULTS_REPLACED: "Policy results replaced",
  CUSTOMER_MESSAGE_SENT: "The customer was told",
  RECORD_REPLACED: "Record replaced",
};

const DECISIONS: Record<NonNullable<AuditEventView["decision"]>, string> = {
  APPROVE: "Approved by a person",
  REJECT: "Rejected by a person",
  SEND_BACK: "Sent back by a person",
};

/** What happened. A decision says which one; a case taken off the list says so. */
export function eventWords(event: AuditEventView): string {
  if (event.decision) return DECISIONS[event.decision];
  if (event.action === "CASE_STATUS_CHANGED" && event.subject_ref === REMOVED) return "Case deleted from the list";
  return ACTION_LABELS[event.action] ?? event.action;
}

const REMOVED = "REMOVED";
/** Written by our own set-up script for the demo cases, which has no user account. */
const SETUP = new Set(["demo-setup", "synthetic"]);

/** Who did it: the username. An event of the system itself has nobody. */
export function whoWords(event: AuditEventView): string {
  if (event.actor_name) return event.actor_name;
  if (!event.actor_user_id) return "the system";
  return SETUP.has(event.actor_user_id) ? "demo set-up" : event.actor_user_id;
}

/** The chain check in words. A broken chain names the first event that does not match. */
export function verifyMessage(result: AuditVerifyResponse): string {
  if (result.ok) {
    return `Chain intact: ${result.events_checked} event${result.events_checked === 1 ? "" : "s"} checked, each hash links to the one before it.`;
  }
  const at = result.first_broken_seq === null || result.first_broken_seq === undefined ? "an unknown event" : `event #${result.first_broken_seq}`;
  return `Chain broken at ${at}: the log was changed after it was written. Report this to the administrator.`;
}

/** "Events 51 to 100 of 230", or nothing to show on an empty log. */
export function pageLabel(page: number, pageSize: number, shown: number, total: number): string {
  if (total === 0 || shown === 0) return "";
  const first = (page - 1) * pageSize + 1;
  return `Events ${first} to ${first + shown - 1} of ${total}`;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "23 Dec 2026, 12:35 pm" (guide v2 page 18), in the browser's time zone unless one is given. Built from numeric
 * parts and fixed month names, so it never depends on a locale's spelling; an unreadable date is shown as sent. */
export function whenText(at: string, timeZone?: string): string {
  const date = new Date(at);
  if (Number.isNaN(date.getTime())) return at;
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone,
    year: "numeric",
    month: "numeric",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
  }).formatToParts(date);
  const part = (type: Intl.DateTimeFormatPartTypes) => parts.find((p) => p.type === type)?.value ?? "";
  const month = MONTHS[Number(part("month")) - 1] ?? part("month");
  return `${part("day")} ${month} ${part("year")}, ${part("hour")}:${part("minute")} ${part("dayPeriod").toLowerCase()}`;
}

type ListState = { kind: "loading" } | { kind: "error"; error: ApiError } | { kind: "ready"; data: AuditListResponse };
type VerifyState =
  | { kind: "idle" }
  | { kind: "running" }
  | { kind: "error"; error: ApiError }
  | { kind: "done"; result: AuditVerifyResponse };

export function AuditView({ client, isAdmin, caseId }: { client: AuditClient; isAdmin: boolean; caseId?: string }) {
  const [page, setPage] = useState(1);
  const [list, setList] = useState<ListState>({ kind: "loading" });
  const [verify, setVerify] = useState<VerifyState>({ kind: "idle" });
  const [reloads, setReloads] = useState(0);

  useEffect(() => {
    let active = true;
    setList({ kind: "loading" });
    client
      .listAudit({ page, pageSize: PAGE_SIZE, caseId })
      .then((data) => active && setList({ kind: "ready", data }))
      .catch((err: unknown) => active && setList({ kind: "error", error: toApiError(err) }));
    return () => {
      active = false;
    };
  }, [client, page, caseId, reloads]);

  const runVerify = useCallback(() => {
    setVerify({ kind: "running" });
    client
      .verifyAudit()
      .then((result) => {
        setVerify({ kind: "done", result });
        setReloads((n) => n + 1); // the check records itself in the log; show that event too
      })
      .catch((err: unknown) => setVerify({ kind: "error", error: toApiError(err) }));
  }, [client]);

  const data = list.kind === "ready" ? list.data : null;
  const lastPage = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  return (
    <section className="audit" aria-labelledby="audit-title">
      {caseId && <BackLink to={`/cases/${encodeURIComponent(caseId)}`}>{caseId}</BackLink>}
      <div className="page-head"><h1 id="audit-title">Audit trail{caseId ? ` for ${caseId}` : ""}</h1></div>
      <p className="muted audit-intro">
        Every sign-in, analysis, answer and decision, newest first. Each line carries a code made from the line before it, so
        if anyone changes an old line, the chain breaks{isAdmin ? " and the check below shows where" : ""}.
      </p>

      {/* The chain check comes first (guide v2 page 18): one line, the result beside its button. Admins only. */}
      {isAdmin && (
        <div className="card audit-check" aria-labelledby="verify-title">
          <h2 id="verify-title">Chain check</h2>
          <button type="button" onClick={runVerify} disabled={verify.kind === "running"}>
            {verify.kind === "running" ? "Checking…" : "Verify the hash chain"}
          </button>
          <div className="audit-check-result" aria-live="polite">
            {verify.kind === "done" && (
              <div className={verify.result.ok ? "ok" : "error"} role={verify.result.ok ? "status" : "alert"}>
                {verifyMessage(verify.result)}
              </div>
            )}
            {verify.kind === "error" && <ErrorNotice error={verify.error} />}
          </div>
        </div>
      )}

      {client.tryAudit && !caseId && <ChainTrial client={{ tryAudit: (seq) => client.tryAudit!(seq) }} />}

      <div aria-live="polite">
        {list.kind === "loading" && <Loader>Loading the audit trail…</Loader>}
        {list.kind === "error" && <ErrorNotice error={list.error} />}
        {data && data.items.length === 0 && <p>No audit events yet.</p>}
      </div>

      {data && data.items.length > 0 && (
        <>
          {/* Below 1000 px the table scrolls sideways in its own box (guide v2 page 13). */}
          <div className="audit-table">
            <table>
              <caption className="muted">{pageLabel(data.page, data.page_size, data.items.length, data.total)}</caption>
              <thead>
                <tr>
                  <th scope="col" className="num">
                    #
                  </th>
                  <th scope="col">What</th>
                  <th scope="col">Case</th>
                  <th scope="col">Hash</th>
                  <th scope="col">When</th>
                  <th scope="col">Who</th>
                  <th scope="col">Code</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((event) => (
                  <AuditRow key={event.seq} event={event} />
                ))}
              </tbody>
            </table>
          </div>
          <p className="audit-pager">
            <button type="button" onClick={() => setPage((p) => p - 1)} disabled={page <= 1}>
              Newer
            </button>{" "}
            <button type="button" onClick={() => setPage((p) => p + 1)} disabled={page >= lastPage}>
              Older
            </button>
          </p>
        </>
      )}
    </section>
  );
}

/** Somebody tries to change an old line. It happens in a copy in the server's memory; the real log is only read. */
export function ChainTrial({ client }: { client: { tryAudit(seq?: number): Promise<ChainTrialView> } }) {
  const [seq, setSeq] = useState("");
  const [trial, setTrial] = useState<ChainTrialView | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const go = () => {
    setError(null);
    client.tryAudit(seq === "" ? undefined : Number(seq)).then(setTrial, (e: unknown) => { setTrial(null); setError(toApiError(e)); });
  };
  return (
    <div className="card audit-trial" aria-labelledby="trial-title">
      <h2 id="trial-title">Try to change the history</h2>
      <form onSubmit={(e) => { e.preventDefault(); go(); }}>
        <label>Line to change <input type="number" min={1} value={seq} placeholder="any" onChange={(e) => setSeq(e.target.value)} /></label> <button type="submit">Change it in a copy</button>
      </form>
      {error && <ErrorNotice error={error} />}
      {trial && (
        <div role="status">
          <ol>
            <li>We copied all {trial.events} lines and changed line #{trial.changed_seq} ({(ACTION_LABELS as Record<string, string>)[trial.action] ?? trial.action}), so that somebody else seems to have done it.</li>
            <li><strong>{trial.found_at === null ? "The check did not find it." : `The check found it at line #${trial.found_at}.`}</strong></li>
            <li>Then a clever cheat gives that line a fresh code. <strong>{trial.found_at_with_new_code === null || trial.found_at_with_new_code === undefined ? "This was not found, because it is the last line and nothing follows it yet." : `The check found it at line #${trial.found_at_with_new_code}, because the next line still holds the old code.`}</strong></li>
          </ol>
          <p className="muted">The real audit trail was only read. Somebody who can rewrite every line after it, on the server itself, would need to be caught another way: by keeping the last code outside this computer.</p>
        </div>
      )}
    </div>
  );
}

/** A long hash inside a reference is cut in the middle; the whole text is in the tooltip. */
export function shortRef(text: string): string {
  if (text in STATUS_LABELS) return STATUS_LABELS[text as keyof typeof STATUS_LABELS].toLowerCase();
  return text.replace(/[0-9a-f]{24,}/g, (hash) => shortHash(hash));
}

const DASH = <span className="muted">—</span>;

/** One event, in the guide's column order (#, what, case, hash, when), then who and code. `subject_ref` and the ids
 * are stored text: shown as plain text, never as HTML. */
export function AuditRow({ event }: { event: AuditEventView }) {
  return (
    <tr>
      <td className="num">{event.seq}</td>
      <td className="audit-what">
        {eventWords(event)}
        {event.subject_ref && event.subject_ref !== REMOVED ? <span className="muted" title={event.subject_ref}> · {shortRef(event.subject_ref)}</span> : null}
      </td>
      <td className="audit-case">
        {event.case_id ? <Link to={`/cases/${encodeURIComponent(event.case_id)}`}>{event.case_id}</Link> : DASH}
      </td>
      <td>
        <code className="audit-hash" title={event.event_hash}>
          {shortHash(event.event_hash)}
        </code>
      </td>
      <td className="audit-when">{whenText(event.at)}</td>
      <td className="audit-who">{whoWords(event)}</td>
      <td className="audit-code" title={event.error_code ?? undefined}>{event.error_code ? shortRef(event.error_code) : DASH}</td>
    </tr>
  );
}

/** The routed page: the signed-in user's client. Analysts have no access (the server answers E-AUTH-003). */
export function AuditPage() {
  const { client, session } = useAuth();
  const role = session?.user.role;
  if (role !== "officer" && role !== "admin") {
    return <p role="alert">Your role does not allow this action.</p>;
  }
  return <AuditView client={client} isAdmin={role === "admin"} />;
}
