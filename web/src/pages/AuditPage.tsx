// Audit trail screen (W3-RS-04): the hash-chained audit log, newest first, and (admins only) the chain check.
// Reads GET /api/v1/audit (officers and admins) and GET /api/v1/audit/verify (admins). The server writes and
// verifies the chain; this screen only shows what it returns. Every string from the log is rendered as plain text.
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import type { AuditAction, AuditEventView, AuditListResponse, AuditVerifyResponse } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ErrorNotice, shortHash } from "../components/common";
import { type ApiError, toApiError } from "../errors";

/** What the screen needs from the API client (a fake in the tests). */
export interface AuditClient {
  listAudit(filter: { page?: number; pageSize?: number; caseId?: string }): Promise<AuditListResponse>;
  verifyAudit(): Promise<AuditVerifyResponse>;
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
  RECORD_REPLACED: "Record replaced",
};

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
      <h1 id="audit-title">Audit trail{caseId ? ` for ${caseId}` : ""}</h1>
      <p className="muted audit-intro">
        Every sign-in, analysis run, answer and decision, newest first. Each event's hash covers the event before it,
        so a change to any past event breaks the chain.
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

      <div aria-live="polite">
        {list.kind === "loading" && <p>Loading the audit trail…</p>}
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

const DASH = <span className="muted">—</span>;

/** One event, in the guide's column order (#, what, case, hash, when), then who and code. `subject_ref` and the ids
 * are stored text: shown as plain text, never as HTML. */
export function AuditRow({ event }: { event: AuditEventView }) {
  return (
    <tr>
      <td className="num">{event.seq}</td>
      <td className="audit-what">
        {ACTION_LABELS[event.action] ?? event.action}
        {event.subject_ref ? <span className="muted"> · {event.subject_ref}</span> : null}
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
      <td className="audit-who">{event.actor_user_id ?? "system"}</td>
      <td className="audit-code">{event.error_code ?? DASH}</td>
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
