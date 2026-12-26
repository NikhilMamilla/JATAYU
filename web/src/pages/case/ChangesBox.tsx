// "What changed since run 1": the first thing to read when a case was run again. The server compares the last two runs
// that have a result; this only shows it. A check that could not be made again is never shown as an improvement.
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
  DIFFERS: "",
};

export function ChangesBox({ caseId, runNo, client }: { caseId: string; runNo: number; client: Pick<ApiClient, "getChanges"> }) {
  const [changes, setChanges] = useState<ChangesView | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  useEffect(() => {
    let active = true;
    client.getChanges(caseId).then((c) => active && setChanges(c), (e: unknown) => active && setError(toApiError(e)));
    return () => { active = false; };
  }, [client, caseId, runNo]);
  if (error) return <ErrorNotice error={error} />;
  if (!changes?.compared) return null;
  const [before, now] = changes.compared;
  return (
    <section className="box compare changes-box" aria-labelledby="changes-title">
      <h2 id="changes-title" className="box-title">What changed since run {before}</h2>
      <p className="tools-way-head">{changes.headline}</p>
      <p>{changes.detail}</p>
      {changes.decision && <p className="muted">{changes.decision}</p>}
      {changes.rows.length > 0 && (
        <table>
          <thead><tr><th scope="col">What</th><th scope="col">Before (run {before})</th><th scope="col">Now (run {now})</th></tr></thead>
          <tbody>
            {changes.rows.map((r, i) => (
              <tr key={i}><th scope="row">{r.name}{STATE[r.state] && <strong className="changes-state">{STATE[r.state]}</strong>}</th><td>{r.before}</td><td>{r.now}</td></tr>
            ))}
          </tbody>
        </table>
      )}
      {changes.note && <p className="muted">{changes.note}</p>}
    </section>
  );
}
