// "What changed since run 1": the first thing to read when a case was run again. The server compares the last two runs
// that have a result; this only shows it: the answer first, then a table with what became of each point. A check that could not be made again is never shown as an improvement.
import { useEffect, useState } from "react";

import type { ApiClient } from "../../api/client";
import type { ChangesView } from "../../api/types";
import { ErrorNotice } from "../../components/common";
import { type ApiError, toApiError } from "../../errors";

const STATE: Record<ChangesView["rows"][number]["state"], string> = {
  GONE: "Gone",
  SAME: "Still there",
  NEW: "New",
  UNCHECKED: "Not checked",
  DIFFERS: "Changed",
};

const TONE: Record<ChangesView["result"], string> = { GONE: "pass", SAME: "stop", NEW: "stop", UNCHECKED: "warn", NONE: "plain" };

export function ChangesBox({ caseId, runNo, client }: { caseId: string; runNo: number; client: Pick<ApiClient, "getChanges"> }) {
  const [changes, setChanges] = useState<ChangesView | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  useEffect(() => {
    let active = true;
    client.getChanges(caseId).then((c) => active && setChanges(c), (e: unknown) => active && setError(toApiError(e)));
    return () => { active = false; };
  }, [client, caseId, runNo]);
  if (error) return <ErrorNotice error={error} />;
  // Its place is kept while the server compares, so the page does not jump.
  if (!changes) return <div className="run-card run-card-wait" role="status">Comparing this run with the one before…</div>;
  if (!changes.compared) return null;
  const [before, now] = changes.compared;
  return (
    <section className="changes" aria-labelledby="changes-title">
      <div className={`run-card run-card-${TONE[changes.result]}`}>
        <div>
          <h2 id="changes-title" className="run-card-small">What changed since run {before}</h2>
          <p className="run-card-title">{changes.headline}</p>
          <p>{changes.detail}</p>
          {changes.decision && <p className="muted">{changes.decision}</p>}
        </div>
      </div>
      {changes.rows.length > 0 && (
        <table>
          <thead><tr><th scope="col">What</th><th scope="col">Before (run {before})</th><th scope="col">Now (run {now})</th><th scope="col">Change</th></tr></thead>
          <tbody>
            {changes.rows.map((r, i) => (
              <tr key={i}><th scope="row">{r.name}</th><td>{r.before}</td><td>{r.now}</td><td><span className={`changes-state changes-${r.state.toLowerCase()}`}>{STATE[r.state]}</span></td></tr>
            ))}
          </tbody>
        </table>
      )}
      {changes.note && <p className="muted">{changes.note}</p>}
    </section>
  );
}
