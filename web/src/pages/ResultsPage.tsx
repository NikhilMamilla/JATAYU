// Test results (/results, GET /engine/results): our measured numbers, misses included, as the measurement wrote them.
// Every number comes from the server; this page only writes them in words. Each set has its own column and the sets are
// never added together. A share with nothing to divide by is a dash.
import { useEffect, useState } from "react";

import type { ApiClient } from "../api/client";
import type { ResultsView } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { BackLink } from "../components/BackLink";
import { ErrorNotice } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { Loader, Message } from "../ui";
import { longDate } from "./EvidencePanel";

type ResultSet = ResultsView["sets"][number];

export const NOT_REAL = "These are made-up documents. They are not real-world accuracy.";

/** Basis points as a percentage, rounded down as the server sent them: 9833 -> "98.33%", 10000 -> "100%". No value: a dash. */
export function percentText(bp: number | null | undefined): string {
  if (bp === null || bp === undefined) return "—";
  const whole = Math.trunc(bp / 100);
  const rest = bp % 100;
  return rest === 0 ? `${whole}%` : `${whole}.${String(rest).padStart(2, "0")}%`;
}

const ROWS: [label: string, value: (s: ResultSet) => string][] = [
  ["Cases", (s) => String(s.cases)],
  ["Tricks caught", (s) => `${s.caught} of ${s.tricks}`],
  ["Tricks missed", (s) => String(s.missed)],
  ["Honest cases", (s) => String(s.honest)],
  ["False alarms", (s) => `${s.false_alarms} of ${s.honest}`],
  ["Precision", (s) => percentText(s.precision_bp)],
  ["Recall", (s) => percentText(s.recall_bp)],
  ["Made by", (s) => s.made_by],
];

export function ResultsPage() {
  const { client } = useAuth();
  return <Results client={client} />;
}

export function Results({ client }: { client: Pick<ApiClient, "getResults"> }) {
  const [view, setView] = useState<ResultsView | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  useEffect(() => {
    let active = true;
    client.getResults().then((v) => active && setView(v)).catch((e: unknown) => active && setError(toApiError(e)));
    return () => { active = false; };
  }, [client]);

  return (
    <section aria-labelledby="res-title" className="res-page">
      <BackLink to="/engine">How it works</BackLink>
      <div className="page-head">
        <h1 id="res-title">Test results</h1>
        <p>What our checks caught and what they missed, as we measured it.</p>
      </div>
      {error !== null ? (
        <ErrorNotice error={error} />
      ) : view === null ? (
        <Loader kind="page">Reading the results…</Loader>
      ) : !view.available ? (
        <Message tone="note">{view.problem ?? "No results yet."}</Message>
      ) : (
        <Measured view={view} />
      )}
    </section>
  );
}

function Measured({ view }: { view: ResultsView }) {
  const when = view.generated_on ? longDate(view.generated_on) : "an unknown day";
  return (
    <>
      <Message tone="warn">{NOT_REAL}</Message>
      <div className="res-scroll">
        <table className="res-table">
          <caption>Each set on its own. The sets are never added together.</caption>
          <thead>
            <tr>
              <td />
              {view.sets.map((s) => <th key={s.id} scope="col">{s.title}</th>)}
            </tr>
          </thead>
          <tbody>
            {ROWS.map(([label, value]) => (
              <tr key={label}>
                <th scope="row">{label}</th>
                {view.sets.map((s) => <td key={s.id} className="res-num">{value(s)}</td>)}
              </tr>
            ))}
            <tr>
              <th scope="row">Measured</th>
              {view.sets.map((s) => (
                <td key={s.id}>
                  {when}, commit <span className="mono">{view.commit ?? "unknown"}</span>
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
      <dl className="res-words">
        <div><dt>Precision</dt><dd>Of the cases we accused, the share that really had a trick: caught, divided by caught and false alarms.</dd></div>
        <div><dt>Recall</dt><dd>Of the tricks that were tried, the share we caught: caught, divided by tricks tried.</dd></div>
        <div><dt>A dash</dt><dd>There was nothing to divide by, so there is no share.</dd></div>
      </dl>
      <h2 className="res-head">What we missed</h2>
      {view.misses.length === 0 ? (
        <p>The measurement lists no miss.</p>
      ) : (
        <ul className="res-misses">
          {view.misses.map((m) => (
            <li key={`${m.set_id}-${m.what}`}>
              <strong>{m.what}</strong>: {m.count} {m.count === 1 ? "time" : "times"}, in “{m.set_title}”.
            </li>
          ))}
        </ul>
      )}
      {view.sets.some((s) => s.notes.length > 0) && (
        <>
          <h2 className="res-head">Notes from the measurement</h2>
          <ul className="res-notes">
            {view.sets.flatMap((s) => s.notes.map((n) => <li key={`${s.id}-${n}`}>{s.title}: {n}</li>))}
          </ul>
        </>
      )}
      <p className="res-foot">{NOT_REAL}</p>
    </>
  );
}
