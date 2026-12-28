// Audit trail: the system's diary, newest first. Reads GET /api/v1/audit (officers and admins), GET /api/v1/audit/verify
// (admins) and the trial on a copy. The server writes and checks the seals; this screen only shows what it returns.
// Every string from the log is rendered as plain text. /audit?case=ID shows one case.
import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import type { AuditAction, AuditCheckpointView, AuditEventView, AuditListResponse, AuditVerifyResponse, ChainTrialView } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { BackLink } from "../components/BackLink";
import { ErrorNotice, shortHash, STATUS_LABELS } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { Icon, Loader } from "../ui";
import { AuditCheckpoint } from "./AuditCheckpoint";

/** What the screen needs from the API client (a fake in the tests). */
export interface AuditClient {
  listAudit(filter: { page?: number; pageSize?: number; caseId?: string; decisions?: boolean }): Promise<AuditListResponse>;
  verifyAudit(): Promise<AuditVerifyResponse>;
  tryAudit?(seq?: number): Promise<ChainTrialView>;
  auditCheckpoint?(): Promise<AuditCheckpointView>;
}

export const PAGE_SIZE = 50;

/** Every action as a plain sentence. A Record over the generated union, so a new action fails the typecheck until it is
 * named here. */
export const ACTION_WORDS: Readonly<Record<AuditAction, string>> = {
  AUTH_LOGIN_SUCCEEDED: "Signed in",
  AUTH_LOGIN_FAILED: "Tried to sign in, but the name or the password was wrong",
  AUTH_LOCKED_OUT: "Tried to sign in too often, so the sign-in was locked for a while",
  AUTH_LOGOUT: "Signed out",
  CASE_CREATED: "Created the case",
  RUN_STARTED: "Started the analysis",
  RUN_COMPLETED: "Finished the analysis",
  RUN_FAILED: "The analysis stopped before it finished",
  CASE_STATUS_CHANGED: "Moved the case to its next stage",
  DOCUMENT_REGISTERED: "Added a document",
  LEDGER_DRAFT_CREATED: "Wrote the decision into the practice ledger",
  OBJECTION_ANSWERED: "Answered an objection",
  DECISION_ACCEPTED: "Decided the case",
  DECISION_REFUSED: "Tried to decide, and the system said no",
  AUDIT_CHAIN_VERIFIED: "Checked that the diary is untouched",
  JOB_REQUEUED: "Put the analysis back in the queue",
  JOB_ABANDONED: "Gave up on an analysis that no longer answered",
  DOCUMENT_REJECTED: "Refused a document",
  DOCUMENT_UNLOCK_FAILED: "Typed a wrong password for a locked document",
  DOCUMENT_INGESTED: "Read a document",
  USER_CREATED: "Created a user",
  POLICY_RESULTS_REPLACED: "Checked a rule again and stored the new result",
  CUSTOMER_MESSAGE_SENT: "Told the customer",
  RECORD_REPLACED: "Replaced a stored record with a new one",
};
/** For an action this version of the screen does not know. The code itself is under the technical details. */
export const UNKNOWN_ACTION = "Something else was recorded";

const DECIDED: Record<NonNullable<AuditEventView["decision"]>, [words: string, tone: string]> = {
  APPROVE: ["Approved the loan", "ok"],
  REJECT: ["Rejected the loan", "no"],
  SEND_BACK: ["Sent the case back", "back"],
};

/** Why the system refused a decision. */
const REFUSED: Readonly<Record<string, string>> = {
  "E-DEC-001": "the case had changed in the meantime",
  "E-DEC-002": "an objection was still open",
  "E-DEC-003": "only an officer or an admin decides",
  "E-DEC-004": "it was already decided",
  "E-DEC-005": "a hard objection cannot be answered away",
  "E-DEC-006": "a hard rule did not pass",
  "E-DEC-007": "a reason was missing",
  "E-DEC-008": "the person who opened a case cannot approve it",
};

const REMOVED = "REMOVED";

/** What happened, in one plain sentence. */
export function eventWords(event: AuditEventView): string {
  if (event.decision) return DECIDED[event.decision][0];
  if (event.action === "DECISION_REFUSED") {
    const why = REFUSED[event.error_code ?? ""];
    return why ? `${ACTION_WORDS.DECISION_REFUSED}: ${why}` : ACTION_WORDS.DECISION_REFUSED;
  }
  if (event.action === "AUDIT_CHAIN_VERIFIED" && event.error_code) return "Checked the diary, and found a line that was changed";
  if (event.action === "CASE_STATUS_CHANGED") {
    if (event.subject_ref === REMOVED) return "Deleted the case from the list";
    const status = STATUS_LABELS[event.subject_ref as keyof typeof STATUS_LABELS] as string | undefined;
    if (status) return `${ACTION_WORDS.CASE_STATUS_CHANGED}: ${status.charAt(0).toLowerCase()}${status.slice(1)}`;
  }
  return (ACTION_WORDS as Record<string, string | undefined>)[event.action] ?? UNKNOWN_ACTION;
}

function eventTone(event: AuditEventView): string | undefined {
  if (event.decision) return DECIDED[event.decision][1];
  return event.action === "DECISION_REFUSED" || (event.action === "AUDIT_CHAIN_VERIFIED" && event.error_code) ? "no" : undefined;
}

const ROLES = { officer: "Officer", admin: "Admin", analyst: "Analyst" } as const;

/** Who did it, by role. The username is in the tooltip and in the technical details. */
export function whoWords(event: AuditEventView): string {
  if (event.actor_role) return ROLES[event.actor_role];
  if (!event.actor_user_id) return "The system";
  return SETUP.has(event.actor_user_id) ? "Demo set-up" : (event.actor_name ?? event.actor_user_id);
}
/** Written by our own set-up script for the demo cases, which has no user account. */
const SETUP = new Set(["demo-setup", "synthetic"]);

/** Lines that say the same and follow each other within five minutes are one row. */
export function groupEvents(events: readonly AuditEventView[]): AuditEventView[][] {
  const groups: AuditEventView[][] = [];
  for (const event of events) {
    const group = groups.at(-1);
    const last = group?.at(-1);
    const same =
      last !== undefined &&
      last.action === event.action &&
      last.actor_user_id === event.actor_user_id &&
      last.case_id === event.case_id &&
      eventWords(last) === eventWords(event) &&
      dayText(last.at) === dayText(event.at) &&
      Math.abs(Date.parse(last.at) - Date.parse(event.at)) <= 5 * 60_000;
    if (group && same) group.push(event);
    else groups.push([event]);
  }
  return groups;
}

function groupWords(group: readonly AuditEventView[]): string {
  const [first] = group;
  if (!first) return "";
  if (group.length === 1) return eventWords(first);
  if (first.action === "DOCUMENT_REGISTERED") return `Added ${group.length} documents`;
  if (first.action === "DOCUMENT_INGESTED") return `Read ${group.length} documents`;
  return `${eventWords(first)} (${group.length} times)`;
}

/** "Lines 51 to 100 of 230, newest first", or how many there are when all of them are on the page. */
export function pageLabel(data: Pick<AuditListResponse, "page" | "page_size" | "total">, shown: number, about = ""): string {
  if (data.total === 0 || shown === 0) return "";
  if (about && data.total <= data.page_size) return `${data.total} line${data.total === 1 ? "" : "s"} about ${about}`;
  const first = (data.page - 1) * data.page_size + 1;
  return `Lines ${first} to ${first + shown - 1} of ${data.total}${about ? ` about ${about}` : ""}, newest first`;
}

const part = (at: string, options: Intl.DateTimeFormatOptions, timeZone?: string): string => {
  const date = new Date(at);
  return Number.isNaN(date.getTime()) ? at : date.toLocaleString("en-IN", { ...options, timeZone });
};
/** "26 December 2026". An unreadable date is shown as sent. */
export const dayText = (at: string, timeZone?: string) => part(at, { day: "numeric", month: "long", year: "numeric" }, timeZone);
/** "8:35 pm". */
export const timeText = (at: string, timeZone?: string) => part(at, { hour: "numeric", minute: "2-digit", hour12: true }, timeZone);

type VerifyState = { kind: "idle" } | { kind: "running" } | { kind: "error"; error: ApiError } | { kind: "done"; result: AuditVerifyResponse };

export function AuditView({ client, isAdmin, caseId }: { client: AuditClient; isAdmin: boolean; caseId?: string }) {
  const [page, setPage] = useState(1);
  const [decisions, setDecisions] = useState(false);
  const [details, setDetails] = useState(false);
  const [data, setData] = useState<AuditListResponse | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [reloads, setReloads] = useState(0);
  const top = useRef<HTMLDivElement>(null);

  // The old lines stay on the screen until the new ones are here, so nothing jumps.
  useEffect(() => {
    let active = true;
    client
      .listAudit({ page, pageSize: PAGE_SIZE, caseId, decisions })
      .then((next) => { if (active) { setData(next); setError(null); } })
      .catch((err: unknown) => { if (active) { setData(null); setError(toApiError(err)); } });
    return () => { active = false; };
  }, [client, page, caseId, decisions, reloads]);

  const onChecked = useCallback(() => setReloads((n) => n + 1), []); // the check records itself in the log; show that line too
  const lastPage = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;
  const items = data?.items ?? [];
  const label = data ? pageLabel(data, items.length, caseId ? "this case" : decisions ? "decisions" : "") : "";
  const turn = (by: number) => {
    setPage((p) => p + by);
    top.current?.scrollIntoView?.();
  };
  const pager = (
    <div className="audit-pager">
      <button type="button" onClick={() => turn(-1)} disabled={page <= 1}><Icon name="chevron-left" size={16} /> Newer</button>
      <button type="button" onClick={() => turn(1)} disabled={page >= lastPage}>Older <Icon name="chevron-right" size={16} /></button>
    </div>
  );
  const trial = client.tryAudit && !caseId ? client.tryAudit.bind(client) : null;
  let day = "";
  return (
    <section className="audit" aria-labelledby="audit-title">
      {caseId && <BackLink to={`/cases/${encodeURIComponent(caseId)}`}>{items.find((e) => e.business)?.business ?? "Back to case"}</BackLink>}
      <div className="page-head audit-head">
        <h1 id="audit-title">{caseId ? "Audit trail for one case" : "Audit trail"}</h1>
        <p>This is the system's diary: who did what, and when. Every line is sealed to the line before it, so an old line cannot be changed quietly.</p>
      </div>

      {(isAdmin || trial) && (
        <div className={isAdmin && trial ? "audit-tools audit-tools-two" : "audit-tools"}>
          {isAdmin && <ChainCheck client={client} onChecked={onChecked} />}
          {trial && <ChainTrial client={{ tryAudit: trial }} />}
        </div>
      )}
      {client.auditCheckpoint && !caseId && <AuditCheckpoint load={client.auditCheckpoint.bind(client)} />}

      <div aria-live="polite">
        {!data && !error && <Loader>Loading the audit trail…</Loader>}
        {error && <ErrorNotice error={error} />}
      </div>

      {data && (
        <>
          <div className="audit-bar" ref={top}>
            {!caseId && (
              <div className="audit-pick" role="group" aria-label="Show">
                <button type="button" aria-pressed={!decisions} onClick={() => { setDecisions(false); setPage(1); }}>Everything</button>
                <button type="button" aria-pressed={decisions} onClick={() => { setDecisions(true); setPage(1); }}>Only decisions</button>
              </div>
            )}
            <p>{label}</p>
            <div className="audit-right">
              <button type="button" aria-pressed={details} onClick={() => setDetails(!details)}>{details ? "Hide technical details" : "Show technical details"}</button>
              {pager}
            </div>
          </div>
          {items.length === 0 ? (
            <p>{decisions ? "Nobody has decided a case yet." : "Nothing is in the diary yet."}</p>
          ) : (
            <>
              <div className={details ? "audit-table audit-table-details" : "audit-table"}>
                <table>
                  <thead>
                    <tr>
                      <th scope="col">Time</th>
                      <th scope="col">Who</th>
                      <th scope="col">What they did</th>
                      <th scope="col">Business</th>
                      {details && <th scope="col">Line and seal</th>}
                    </tr>
                  </thead>
                  <tbody>
                    {groupEvents(items).map((group) => {
                      const at = dayText(group[0]?.at ?? "");
                      const newDay = at !== day;
                      day = at;
                      return (
                        <Fragment key={group[0]?.seq}>
                          {newDay && <tr className="audit-day"><td colSpan={details ? 5 : 4}>{at}</td></tr>}
                          <AuditRow group={group} details={details} />
                        </Fragment>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              {lastPage > 1 && <div className="audit-bar audit-foot"><p>{label}</p>{pager}</div>}
            </>
          )}
        </>
      )}
    </section>
  );
}

/** Admins only: the server checks the seal on every line. */
function ChainCheck({ client, onChecked }: { client: Pick<AuditClient, "verifyAudit">; onChecked: () => void }) {
  const [state, setState] = useState<VerifyState>({ kind: "idle" });
  const run = () => {
    setState({ kind: "running" });
    client.verifyAudit().then(
      (result) => { setState({ kind: "done", result }); onChecked(); },
      (err: unknown) => setState({ kind: "error", error: toApiError(err) }),
    );
  };
  const [big, small] = state.kind === "done" ? verifyWords(state.result) : state.kind === "running" ? ["Checking…", "Every line is read."] : ["Not checked yet", "The answer shows here."];
  const tone = state.kind === "done" ? (state.result.ok ? " audit-answer-ok" : " audit-answer-bad") : "";
  return (
    <section className="audit-box" aria-labelledby="verify-title">
      <h2 id="verify-title">Has anyone changed the diary?</h2>
      <p>One press checks the seal on every line.</p>
      <button type="button" className="btn-main" onClick={run} disabled={state.kind === "running"}>Check now</button>
      {state.kind === "error" ? <ErrorNotice error={state.error} /> : (
        <div className={`audit-answer${tone}`} role={state.kind === "done" && !state.result.ok ? "alert" : "status"}><strong>{big}</strong><span>{small}</span></div>
      )}
    </section>
  );
}

/** The check in words. A changed diary names the first line that does not fit. */
export function verifyWords(result: AuditVerifyResponse): [big: string, small: string] {
  if (result.ok) return ["No, nothing was changed", `${result.events_checked === 1 ? "The one line was" : `All ${result.events_checked} lines were`} checked. Every seal matches.`];
  const at = result.first_broken_seq === null || result.first_broken_seq === undefined ? "a line" : `line ${result.first_broken_seq}`;
  return [`Yes, ${at} was changed`, "Report this to the administrator."];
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
  const again = trial?.found_at_with_new_code;
  const steps: [string, string][] = [
    ["Secretly change one old line", trial ? `We changed line ${trial.changed_seq} in a copy.` : "as a cheat would"],
    ["Run the same check", !trial ? "on the changed copy" : trial.found_at === null || trial.found_at === undefined ? "The check did not find it." : `Caught at line ${trial.found_at}. Its seal no longer matches.`],
    ["Try to cover it up", !trial ? "by sealing that line again" : again === null || again === undefined ? "Not caught: it is the last line, and nothing follows it yet." : `With a new seal on line ${trial.changed_seq}, line ${again} gives it away.`],
  ];
  return (
    <section className="audit-box" aria-labelledby="trial-title">
      <h2 id="trial-title">What if someone tried to cheat?</h2>
      <form onSubmit={(e) => { e.preventDefault(); go(); }}>
        <p>We try it on a copy. The real diary is not touched. <label>Line to change <input type="number" min={1} value={seq} placeholder="any" onChange={(e) => setSeq(e.target.value)} /></label></p>
        <button type="submit" className="btn-main">Show me</button>
      </form>
      {error && <ErrorNotice error={error} />}
      <ol className={trial ? "audit-story audit-story-on" : "audit-story"} aria-live="polite">
        {steps.map(([name, text], i) => <li key={name}><i aria-hidden="true">{i + 1}</i><strong>{name}</strong><span>{text}</span></li>)}
      </ol>
      <p className="audit-limit">Someone who can write new seals on every later line, on the server itself, must be caught another way: by keeping the last seal outside this computer.</p>
    </section>
  );
}

const DASH = <span className="muted">—</span>;

/** Line numbers of a row: "Line 7", "Lines 5 to 7", or "Lines 3, 7" when they do not follow each other. */
function linesText(group: readonly AuditEventView[]): string {
  const lines = group.map((e) => e.seq).sort((a, b) => a - b);
  const [first = 0] = lines;
  const last = lines.at(-1) ?? first;
  if (lines.length === 1) return `Line ${first}`;
  return last - first === lines.length - 1 ? `Lines ${first} to ${last}` : `Lines ${lines.join(", ")}`;
}

/** One row. `subject_ref`, the business and the ids are stored text: shown as plain text, never as HTML. */
export function AuditRow({ group, details = false }: { group: readonly AuditEventView[]; details?: boolean }) {
  const [event] = group;
  if (!event) return null;
  const oldest = group.at(-1) ?? event;
  const [to, from] = [timeText(event.at), timeText(oldest.at)];
  const who = whoWords(event);
  const more = [event.error_code, ...new Set(group.map((e) => e.subject_ref).filter((r) => r && r !== REMOVED))];
  return (
    <tr className={eventTone(event) && `audit-${eventTone(event)}`}>
      <td className="audit-when">{from === to ? to : `${from} to ${to}`}</td>
      <td><span className={`audit-who audit-who-${event.actor_role ?? "system"}`} title={event.actor_name ?? undefined}>{who}</span></td>
      <td className="audit-what">{groupWords(group)}</td>
      <td className="audit-business">
        {event.case_id ? (
          <>
            {event.business && <Link to={`/cases/${encodeURIComponent(event.case_id)}`}>{event.business}</Link>}
            <Link className="audit-id" to={`/cases/${encodeURIComponent(event.case_id)}`}>{event.case_id}</Link>
          </>
        ) : DASH}
      </td>
      {details && (
        <td className="audit-seal">
          {linesText(group)}
          <small title={event.event_hash}>seal {event.event_hash.slice(0, 8)}</small>
          <small>{event.action}{event.actor_name ? ` by ${event.actor_name}` : ""}</small>
          {more.filter(Boolean).map((text) => <small key={text} title={text ?? undefined}>{shortRef(text ?? "")}</small>)}
        </td>
      )}
    </tr>
  );
}

/** A long hash inside a reference is cut in the middle; the whole text is in the tooltip. */
export function shortRef(text: string): string {
  return text.replace(/[0-9a-f]{24,}/g, (hash) => shortHash(hash));
}

/** The routed page: the signed-in user's client. Analysts have no access (the server answers E-AUTH-003). */
export function AuditPage() {
  const { client, session } = useAuth();
  const [params] = useSearchParams();
  const caseId = params.get("case") ?? undefined;
  const role = session?.user.role;
  if (role !== "officer" && role !== "admin") {
    return <p role="alert">Your role does not allow this action.</p>;
  }
  return <AuditView key={caseId} client={client} isAdmin={role === "admin"} caseId={caseId} />;
}
