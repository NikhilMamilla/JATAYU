// All cases: six counts that filter, a search, and one row for each case. The screen reads every page of the list first,
// so a count or a search never means "of the first 20 only".
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import type { CaseListResponse, CaseSummary, ReviewPacket } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ErrorNotice, StatusChip } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { formatWhen } from "../lib/when";
import { NO_LOAN, type Outcome, packetOutcome, statusOutcome } from "../lib/outcome";
import { Chip, Icon, type IconName, Message, Loader } from "../ui";
import { rupees } from "./EvidencePanel";

type State = { kind: "loading" } | { kind: "error"; error: ApiError } | { kind: "ready"; items: CaseSummary[]; synthetic: boolean };

/** What the screen needs from the API client (a test passes a fake). */
export interface CaseListClient {
  listCases(filter?: { page?: number; pageSize?: number }): Promise<CaseListResponse>;
  /** For the plain answer beside a case that waits for an officer. Without it the row shows the status only. */
  getReview?(caseId: string): Promise<ReviewPacket>;
}

/** The most the server gives at once (API setting page_size_max). */
const PAGE = 100;

/** Every page of the list, one after the other. A case that moved between two pages is listed once. */
export async function loadAllCases(client: CaseListClient): Promise<{ items: CaseSummary[]; synthetic: boolean }> {
  const found = new Map<string, CaseSummary>();
  let synthetic = false;
  for (let page = 1; ; page += 1) {
    const data = await client.listCases({ page, pageSize: PAGE });
    for (const item of data.items) if (!found.has(item.case_id)) found.set(item.case_id, item);
    synthetic ||= data.synthetic;
    if (data.items.length === 0 || page * data.page_size >= data.total) return { items: [...found.values()], synthetic };
  }
}

/** The answer for every case that waits for an officer, six at a time. A case whose answer cannot be read keeps its status. */
export async function loadOutcomes(client: CaseListClient, items: CaseSummary[]): Promise<Record<string, Outcome>> {
  const found: Record<string, Outcome> = {};
  const waiting = items.filter((item) => item.status === "AWAITING_APPROVAL");
  const next = async (): Promise<void> => {
    const item = waiting.shift();
    if (!item) return;
    try {
      const packet = await client.getReview?.(item.case_id);
      if (packet) found[item.case_id] = packetOutcome(packet);
    } catch (err: unknown) {
      if (toApiError(err).code === "E-API-008") found[item.case_id] = NO_LOAN; // the run left no loan to review
    }
    return next();
  };
  await Promise.all(Array.from({ length: 6 }, next));
  return found;
}

export { formatWhen };

export function CaseListPage() {
  const { client, session } = useAuth();
  const canCreate = session?.user.role === "officer" || session?.user.role === "admin";
  return <CaseListView client={client} canCreate={canCreate} />;
}

interface Group {
  label: string;
  icon: IconName;
  /** Missing: every case. */
  statuses?: readonly CaseSummary["status"][];
}
const ALL: Group = { label: "All cases", icon: "list" };
const GROUPS: Group[] = [
  ALL,
  { label: "Waiting for an officer", icon: "user", statuses: ["AWAITING_APPROVAL"] },
  { label: "Agents working", icon: "loader-circle", statuses: ["QUEUED", "RUNNING"] },
  { label: "Need attention", icon: "triangle-alert", statuses: ["NEEDS_DOCS", "INTERRUPTED", "AGENT_FAILED"] },
  { label: "Decided by a person", icon: "check", statuses: ["APPROVED", "REJECTED", "SENT_BACK"] },
  { label: "Not analysed yet", icon: "circle", statuses: ["DRAFT", "UPLOADED"] },
];
const inGroup = (group: Group, item: CaseSummary) => !group.statuses || group.statuses.includes(item.status);

export function CaseListView({ client, canCreate = false }: { client: CaseListClient; canCreate?: boolean }) {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [outcomes, setOutcomes] = useState<Record<string, Outcome>>({});
  const [group, setGroup] = useState(ALL);
  const [search, setSearch] = useState("");

  useEffect(() => {
    let active = true;
    loadAllCases(client)
      .then(async (data) => {
        if (!active) return;
        setState({ kind: "ready", ...data });
        const found = await loadOutcomes(client, data.items);
        if (active) setOutcomes(found);
      })
      .catch((err: unknown) => active && setState({ kind: "error", error: toApiError(err) }));
    return () => {
      active = false;
    };
  }, [client]);

  const items = state.kind === "ready" ? state.items : [];
  const wanted = search.trim().toLowerCase();
  const shown = items.filter((item) => inGroup(group, item) && `${item.applicant_label ?? ""} ${item.case_id}`.toLowerCase().includes(wanted));
  const total = `${items.length} case${items.length === 1 ? "" : "s"}`;
  return (
    <section aria-labelledby="cases-title">
      <div className="page-head cases-head">
        <h1 id="cases-title">Cases</h1>
        <p>Every loan application, and where it stands now.</p>
        <label className="cases-search">
          <Icon name="search" size={20} />
          <input type="search" aria-label="Search business or case number" placeholder="Search business or case number" value={search} onChange={(e) => setSearch(e.target.value)} />
        </label>
        {canCreate && (
          <Link className="btn btn-main" to="/cases/new">
            <Icon name="plus" /> New case
          </Link>
        )}
      </div>
      <div aria-live="polite">
        {state.kind === "loading" && <Loader>Loading cases…</Loader>}
        {state.kind === "error" && <ErrorNotice error={state.error} />}
        {state.kind === "ready" && items.length === 0 && <Message tone="note">No cases yet.</Message>}
      </div>
      {state.kind === "ready" && items.length > 0 && (
        <>
          <div className="case-groups" role="group" aria-label="Show">
            {GROUPS.map((g) => (
              <button key={g.label} type="button" aria-pressed={g === group} onClick={() => setGroup(g)}>
                <Icon name={g.icon} size={20} />
                <span>{g.label}</span>
                <strong>{items.filter((item) => inGroup(g, item)).length}</strong>
              </button>
            ))}
          </div>
          <div className="case-table">
            <table>
              <thead>
                <tr>
                  <th scope="col">Business</th>
                  <th scope="col" className="num">Asked for</th>
                  <th scope="col">Status</th>
                  <th scope="col">Why</th>
                  <th scope="col">Updated</th>
                  <th scope="col"><span className="sr-only">Open</span></th>
                </tr>
              </thead>
              <tbody>
                {shown.map((item) => (
                  <CaseRow key={item.case_id} item={item} outcome={outcomes[item.case_id] ?? statusOutcome(item.status)} />
                ))}
              </tbody>
            </table>
          </div>
          {shown.length === 0 && (
            <div className="case-none">
              <strong>No case matches.</strong>
              <button type="button" onClick={() => { setSearch(""); setGroup(ALL); }}>Show all cases</button>
            </div>
          )}
          <p className="table-foot muted" role="status">
            {shown.length} of {total}
            {state.synthetic ? " · made-up data" : ""}
          </p>
        </>
      )}
    </section>
  );
}

/** The year is left out while it is this year, as the column is narrow. */
const shortWhen = (iso: string) => formatWhen(iso).replace(` ${new Date().getFullYear()},`, ",");

/** One case row. The business name is untrusted text (CaseRecord.applicant_name): rendered as plain text only. The
 * case id is a link whose whole text is the id (the browser checks find it that way). A click anywhere opens the case. */
export function CaseRow({ item, outcome = null }: { item: CaseSummary; outcome?: Outcome | null }) {
  const navigate = useNavigate();
  const to = `/cases/${encodeURIComponent(item.case_id)}`;
  return (
    <tr onClick={(e) => { if (!(e.target as HTMLElement).closest("a")) navigate(to); }}>
      <td className="business">
        {item.applicant_label ? <Link className="business-name" to={to}>{item.applicant_label}</Link> : <span className="business-name">—</span>}
        <Link className="business-id" to={to}>{item.case_id}</Link>
      </td>
      <td className="num">{item.requested_amount_paise === null || item.requested_amount_paise === undefined ? "—" : rupees(item.requested_amount_paise)}</td>
      <td className="case-status">
        {outcome ? (
          <Chip tone={outcome.tone} icon={outcome.icon}>
            {outcome.word}
          </Chip>
        ) : (
          <StatusChip status={item.status} />
        )}
      </td>
      <td>{outcome?.why}</td>
      <td className="when">{shortWhen(item.updated_at)}</td>
      <td className="case-open"><span className="btn" aria-hidden="true">Open <Icon name="arrow-right" size={14} /></span></td>
    </tr>
  );
}
