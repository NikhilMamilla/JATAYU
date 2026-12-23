import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import type { CaseListResponse, CaseSummary } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ErrorNotice, StatusChip } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { formatInrOrDash } from "../lib/formatInr";
import { Icon, Message } from "../ui";

type State = { kind: "loading" } | { kind: "error"; error: ApiError } | { kind: "ready"; data: CaseListResponse };

/** What the screen needs from the API client (a test passes a fake). */
export interface CaseListClient {
  listCases(): Promise<CaseListResponse>;
}

/** "21 Dec 2026, 2:19 pm" (guide page 7): the day, the month in words, a 12-hour clock. */
export function formatWhen(iso: string, timeZone?: string): string {
  return new Date(iso).toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
    timeZone,
  });
}

export function CaseListPage() {
  const { client, session } = useAuth();
  const canCreate = session?.user.role === "officer" || session?.user.role === "admin";
  return <CaseListView client={client} canCreate={canCreate} />;
}

export function CaseListView({ client, canCreate = false }: { client: CaseListClient; canCreate?: boolean }) {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    let active = true;
    client
      .listCases()
      .then((data) => active && setState({ kind: "ready", data }))
      .catch((err: unknown) => active && setState({ kind: "error", error: toApiError(err) }));
    return () => {
      active = false;
    };
  }, [client]);

  return (
    <section aria-labelledby="cases-title">
      <div className="page-head">
        <h1 id="cases-title">Cases</h1>
        {canCreate && (
          <Link className="btn btn-main" to="/cases/new">
            <Icon name="plus" /> New case
          </Link>
        )}
      </div>
      <div aria-live="polite">
        {state.kind === "loading" && <p>Loading cases…</p>}
        {state.kind === "error" && <ErrorNotice error={state.error} />}
        {state.kind === "ready" && state.data.items.length === 0 && <Message tone="note">No cases yet.</Message>}
      </div>
      {state.kind === "ready" && state.data.items.length > 0 && <CaseCounts data={state.data} />}
      {state.kind === "ready" && state.data.items.length > 0 && (
        <div className="case-table">
          <table>
            <thead>
              <tr>
                <th scope="col">Business</th>
                <th scope="col">Case</th>
                <th scope="col" className="num">
                  Asked for
                </th>
                <th scope="col">Status</th>
                <th scope="col" className="num">
                  Updated
                </th>
              </tr>
            </thead>
            <tbody>
              {state.data.items.map((item) => (
                <CaseRow key={item.case_id} item={item} />
              ))}
            </tbody>
          </table>
          <p className="table-foot muted">
            {state.data.total} case{state.data.total === 1 ? "" : "s"}
            {state.data.synthetic ? " · synthetic data" : ""}
          </p>
        </div>
      )}
    </section>
  );
}

const COUNTS: [string, readonly CaseSummary["status"][]][] = [
  ["Agents working", ["QUEUED", "RUNNING"]],
  ["Waiting for an officer", ["AWAITING_APPROVAL"]],
  ["Need attention", ["NEEDS_DOCS", "INTERRUPTED", "AGENT_FAILED"]],
  ["Decided by a person", ["APPROVED", "REJECTED", "SENT_BACK"]],
];

/** Counts of the listed cases by where they stand. Only when the page lists every case, so a count is never partial. */
export function CaseCounts({ data }: { data: CaseListResponse }) {
  if (data.items.length !== data.total) return null;
  return (
    <dl className="case-counts">
      {COUNTS.map(([label, statuses]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{data.items.filter((item) => statuses.includes(item.status)).length}</dd>
        </div>
      ))}
    </dl>
  );
}

/** One case row. The business name is untrusted text (CaseRecord.applicant_name): rendered as plain text only. The
 * case id is a link whose whole text is the id (the browser checks find it that way). */
export function CaseRow({ item }: { item: CaseSummary }) {
  return (
    <tr>
      <td className="business">{item.applicant_label ?? "—"}</td>
      <td>
        <Link className="mono" to={`/cases/${encodeURIComponent(item.case_id)}`}>
          {item.case_id}
        </Link>
      </td>
      <td className="num">{formatInrOrDash(item.requested_amount_paise)}</td>
      <td>
        <StatusChip status={item.status} />
      </td>
      <td className="num when">{formatWhen(item.updated_at)}</td>
    </tr>
  );
}
