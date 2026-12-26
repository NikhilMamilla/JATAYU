import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import type { CaseListResponse, CaseSummary, ReviewPacket } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ErrorNotice, StatusChip } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { formatInrOrDash } from "../lib/formatInr";
import { formatWhen } from "../lib/when";
import { NO_LOAN, type Outcome, packetOutcome, statusOutcome } from "../lib/outcome";
import { Chip, Icon, Message, Loader } from "../ui";

type State = { kind: "loading" } | { kind: "error"; error: ApiError } | { kind: "ready"; data: CaseListResponse };

/** What the screen needs from the API client (a test passes a fake). */
export interface CaseListClient {
  listCases(): Promise<CaseListResponse>;
  /** For the plain answer beside a case that waits for an officer. Without it the row shows the status only. */
  getReview?(caseId: string): Promise<ReviewPacket>;
}

/** The answer for every case that waits for an officer. A case whose answer cannot be read keeps its status. */
export async function loadOutcomes(client: CaseListClient, items: CaseSummary[]): Promise<Record<string, Outcome>> {
  const found: Record<string, Outcome> = {};
  await Promise.all(
    items
      .filter((item) => item.status === "AWAITING_APPROVAL")
      .map(async ({ case_id }) => {
        try {
          const packet = await client.getReview?.(case_id);
          if (packet) found[case_id] = packetOutcome(packet);
        } catch (err: unknown) {
          if (toApiError(err).code === "E-API-008") found[case_id] = NO_LOAN; // the run left no loan to review
        }
      }),
  );
  return found;
}

export { formatWhen };

export function CaseListPage() {
  const { client, session } = useAuth();
  const canCreate = session?.user.role === "officer" || session?.user.role === "admin";
  return <CaseListView client={client} canCreate={canCreate} />;
}

export function CaseListView({ client, canCreate = false }: { client: CaseListClient; canCreate?: boolean }) {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [outcomes, setOutcomes] = useState<Record<string, Outcome>>({});

  useEffect(() => {
    let active = true;
    client
      .listCases()
      .then(async (data) => {
        if (!active) return;
        setState({ kind: "ready", data });
        const found = await loadOutcomes(client, data.items);
        if (active) setOutcomes(found);
      })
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
        {state.kind === "loading" && <Loader>Loading cases…</Loader>}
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
                <CaseRow key={item.case_id} item={item} outcome={outcomes[item.case_id] ?? statusOutcome(item.status)} />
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
export function CaseRow({ item, outcome = null }: { item: CaseSummary; outcome?: Outcome | null }) {
  return (
    <tr>
      <td className="business">
        {item.applicant_label ? (
          <Link to={`/cases/${encodeURIComponent(item.case_id)}`}>{item.applicant_label}</Link>
        ) : (
          "—"
        )}
      </td>
      <td>
        <Link className="mono" to={`/cases/${encodeURIComponent(item.case_id)}`}>
          {item.case_id}
        </Link>
      </td>
      <td className="num">{formatInrOrDash(item.requested_amount_paise)}</td>
      <td>
        {outcome ? (
          <Chip tone={outcome.tone} icon={outcome.icon}>
            {outcome.word}
          </Chip>
        ) : (
          <StatusChip status={item.status} />
        )}
        {outcome && <p className="case-why">{outcome.why}</p>}
      </td>
      <td className="num when">{formatWhen(item.updated_at)}</td>
    </tr>
  );
}
