import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import type { CaseListResponse, CaseSummary } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ErrorNotice, StatusChip } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { formatInrOrDash } from "../lib/formatInr";

type State = { kind: "loading" } | { kind: "error"; error: ApiError } | { kind: "ready"; data: CaseListResponse };

export function CaseListPage() {
  const { client } = useAuth();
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
      <h1 id="cases-title">Cases</h1>
      <div aria-live="polite">
        {state.kind === "loading" && <p>Loading cases…</p>}
        {state.kind === "error" && <ErrorNotice error={state.error} />}
        {state.kind === "ready" && state.data.items.length === 0 && <p>No cases yet.</p>}
      </div>
      {state.kind === "ready" && state.data.items.length > 0 && (
        <table>
          <caption className="muted">
            {state.data.total} case{state.data.total === 1 ? "" : "s"}
            {state.data.synthetic ? " · synthetic data" : ""}
          </caption>
          <thead>
            <tr>
              <th scope="col">Case</th>
              <th scope="col">Applicant (synthetic)</th>
              <th scope="col">Status</th>
              <th scope="col" className="num">
                Requested
              </th>
              <th scope="col">Updated</th>
            </tr>
          </thead>
          <tbody>
            {state.data.items.map((item) => (
              <CaseRow key={item.case_id} item={item} />
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

/** One case row. The applicant name is untrusted text (CaseRecord.applicant_name): rendered as plain text only. */
export function CaseRow({ item }: { item: CaseSummary }) {
  return (
    <tr>
      <td>
        <Link to={`/cases/${encodeURIComponent(item.case_id)}`}>{item.case_id}</Link>
      </td>
      <td>{item.applicant_label ?? "—"}</td>
      <td>
        <StatusChip status={item.status} />
      </td>
      <td className="num">{formatInrOrDash(item.requested_amount_paise)}</td>
      <td>{new Date(item.updated_at).toLocaleString("en-IN")}</td>
    </tr>
  );
}
