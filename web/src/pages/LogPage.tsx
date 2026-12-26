// "Behind the screen" (/cases/:caseId/log): every row the agents wrote in this run, in the order and at the millisecond
// they wrote it (GET /cases/{id}/activity), with one plain sentence from the results of the same run. It fills by itself
// while a run is going.
import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";

import type { ApiClient } from "../api/client";
import type { ActivityView } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { BackLink } from "../components/BackLink";
import { CaseError } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { documentName } from "../lib/documents";
import { AGENT_INFO } from "./engine/agents";
import { explain, type Records } from "./steps/explain";
import { loadSteps } from "./StepsPage";
import { Loader } from "../ui";

type Line = ActivityView["lines"][number];
const LIVE = new Set(["QUEUED", "RUNNING"]);
const many = (n: number, one: string, more = `${one}s`) => `${n} ${n === 1 ? one : more}`;

export function agentName(id: string): string {
  return AGENT_INFO.find((a) => a.id === id)?.name ?? id;
}

/** One log line in words. Counts and names only; the case page has the values. */
export function lineText(l: Line): string {
  switch (l.kind) {
    case "DOCUMENT": return `Read: ${documentName(l.text)}`;
    case "FIGURE": return `Worked out ${many(l.count, "figure")}`;
    case "FINDING": return `Found: ${l.text}${l.count > 1 ? `, ${l.count} times` : ""}`;
    case "GRADE": return "Gave the risk grade";
    case "RULE": return `Checked ${many(l.count, "rule")}`;
    case "LOAN": return "Worked out the loan";
    case "OBJECTION": return `Objected: ${l.text}${l.count > 1 ? `, ${l.count} times` : ""}`;
    case "MEMO": return "Wrote the memo";
    default: return l.text;
  }
}

export function timeText(ms: number): string {
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(2)} s`;
}

/** How long to wait before the next line of a replay: the real gaps, stretched to about 20 seconds, never boring. */
export function replayWait(lines: readonly Line[], at: number): number {
  const gap = (lines[at]?.after_ms ?? 0) - (lines[at - 1]?.after_ms ?? 0);
  const whole = Math.max(1, (lines[lines.length - 1]?.after_ms ?? 0) - (lines[0]?.after_ms ?? 0));
  return Math.min(1200, Math.max(180, (gap / whole) * 20_000));
}

const TYPES: [kind: string, word: string, means: string][] = [
  ["FIGURE", "Figure", "A number worked out"],
  ["FINDING", "Finding", "A problem spotted"],
  ["MESSAGE", "Message", "One agent asking another"],
  ["RULE", "Rules", "The lender's rules checked"],
  ["GRADE", "Grade", "Risk, from A to E"],
  ["LOAN", "Loan", "The loan worked out"],
  ["OBJECTION", "Objection", "A reason to say no"],
  ["MEMO", "Memo", "The report for the officer"],
];
const typeWord = (kind: string) => TYPES.find(([k]) => k === kind)?.[1] ?? (kind === "DOCUMENT" ? "Document" : kind);

function Tag({ kind }: { kind: string }) {
  return <span className={`log-tag log-tag-${kind.toLowerCase()}`}>{typeWord(kind)}</span>;
}

type LogClient = Pick<ApiClient, "getActivity"> & Partial<Pick<ApiClient, "getCase" | "getReview" | "getWorkflow">>;

export function LogPage() {
  const { caseId = "" } = useParams();
  const { client } = useAuth();
  return <Log caseId={caseId} client={client} />;
}

export function Log({ caseId, client }: { caseId: string; client: LogClient }) {
  const [view, setView] = useState<ActivityView | null>(null);
  const [records, setRecords] = useState<(Records & { live: boolean }) | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [shown, setShown] = useState<number | null>(null); // how many lines a replay has reached; null shows all
  const live = view === null || LIVE.has(view.status);
  useEffect(() => {
    if (!live) return;
    let active = true;
    const load = () => client.getActivity(caseId).then((v) => active && setView(v)).catch((e: unknown) => active && setError(toApiError(e)));
    void load();
    const timer = window.setInterval(() => void load(), 700);
    return () => { active = false; window.clearInterval(timer); };
  }, [client, caseId, live]);
  useEffect(() => {
    if (!client.getCase || !client.getReview || !client.getWorkflow) return;
    let active = true;
    // Extra help: without the results the log still shows every line, only without the sentences.
    loadSteps(client as Required<LogClient>, caseId).then((r) => active && setRecords({ ...r, live }), () => undefined);
    return () => { active = false; };
  }, [client, caseId, live]);
  const total = view?.lines.length ?? 0;
  useEffect(() => {
    if (shown === null || !view) return;
    if (shown >= total) { setShown(null); return; }
    const timer = window.setTimeout(() => setShown((n) => (n === null ? null : n + 1)), replayWait(view.lines, shown));
    return () => window.clearTimeout(timer);
  }, [shown, total, view]);
  if (error && !view) return <section><BackLink /><CaseError error={error} /></section>;
  if (!view) return <Loader kind="page">Reading the log…</Loader>;
  const talk = view.lines.filter((l) => l.kind === "MESSAGE").length;
  const agents = new Set(view.lines.map((l) => l.agent)).size;
  const lines = view.lines.slice(0, shown ?? undefined);
  // The sentences wait for the finished run: before that a result can still change.
  const why = (l: Line, i: number) => (records && !records.live ? explain(l, view.lines.slice(0, i), records) : null);
  /** How many lines in a row, from line `i`, are of one agent. */
  const turn = (i: number) => { let n = i; while (lines[n]?.agent === lines[i]?.agent) n += 1; return n - i; };
  const took = view.total_ms ?? null;
  return (
    <section className="log" aria-labelledby="log-title">
      <div className="case-head">
        <BackLink to={`/cases/${encodeURIComponent(caseId)}/steps`}>Step by step</BackLink>
        <h1 id="log-title" className="steps-title">{records ? `${records.detail.applicant_label ?? caseId}, behind the screen` : "Behind the screen"}</h1>
        {total > 1 && !live && (
          <div className="case-actions">
            <button type="button" className="btn-main log-play" onClick={() => setShown(shown === null ? 1 : null)}>{shown === null ? "Watch it again" : "Show everything"}</button>
          </div>
        )}
      </div>
      <dl className="log-stats">
        <div><dt>Agents</dt><dd>{agents}</dd><dd>Each one has a single job.</dd></div>
        <div><dt>Records written</dt><dd>{view.lines.reduce((n, l) => n + l.count, 0)}</dd><dd>Figures, findings, rules and notes that they saved.</dd></div>
        <div><dt>Messages between them</dt><dd>{talk}</dd><dd>One agent asking another to check or explain.</dd></div>
        <div><dt>Time taken</dt><dd>{took === null ? "—" : timeText(took)}</dd><dd>{took === null ? (live ? "The agents are still working." : "This run has no end time.") : `From the start of the run to its end.${took < 1000 ? " 1000 ms is one second." : ""}`}</dd></div>
      </dl>
      <div className="log-how">
        <h2>How to read this</h2>
        <p>Read from top to bottom. Each line is something an agent saved, and the time counts from the start of the run.</p>
        <dl>{TYPES.map(([kind, , means]) => <div key={kind}><dt><Tag kind={kind} /></dt><dd>{means}</dd></div>)}</dl>
      </div>
      {shown !== null && (
        <div className="log-replay">
          <progress max={total} value={shown} aria-label="How far the replay is" />
          <span>{shown} of {total} lines · the same order, slowed down</span>
        </div>
      )}
      {total === 0 ? <p className="log-end">No agent has written anything yet.</p> : (
        <table className="log-table">
          <colgroup><col className="log-col-time" /><col className="log-col-agent" /><col className="log-col-type" /><col /></colgroup>
          <thead><tr><th scope="col">Time</th><th scope="col">Agent</th><th scope="col">Type</th><th scope="col">What happened</th></tr></thead>
          <tbody aria-live={live ? "polite" : undefined}>
            {lines.map((l, i) => {
              const first = lines[i - 1]?.agent !== l.agent;
              const sentence = why(l, i);
              return (
                <tr key={i} className={`log-${l.kind.toLowerCase()}${first ? " log-first" : ""}`}>
                  <td className="log-time">{timeText(l.after_ms)}</td>
                  {first && <th scope="rowgroup" rowSpan={turn(i)} className="log-agent">{agentName(l.agent)}<small>{AGENT_INFO.find((a) => a.id === l.agent)?.question}</small></th>}
                  <td className="log-type"><Tag kind={l.kind} /></td>
                  <td className="log-text">
                    {l.kind === "MESSAGE" && <strong>{agentName(l.agent)} to {agentName(l.to ?? "")}: </strong>}
                    {lineText(l)}
                    {sentence && <p>{sentence}</p>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      <p className="log-end">{LIVE.has(view.status) ? "They are still working. " : ""}The agents only prepare the case. A person approves or rejects it.</p>
    </section>
  );
}
