// "Behind the screen" (/cases/:caseId/log): every row the agents wrote in this run, in the order and at the millisecond
// they wrote it (GET /cases/{id}/activity). It fills by itself while a run is going.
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

export function LogPage() {
  const { caseId = "" } = useParams();
  const { client } = useAuth();
  return <Log caseId={caseId} client={client} />;
}

export function Log({ caseId, client }: { caseId: string; client: Pick<ApiClient, "getActivity"> }) {
  const [view, setView] = useState<ActivityView | null>(null);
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
  return (
    <section className="log" aria-labelledby="log-title">
      <BackLink to={`/cases/${encodeURIComponent(caseId)}/steps`}>Step by step</BackLink>
      <h1 id="log-title">Behind the screen</h1>
      <p className="log-lead">
        {view.lines.length === 0
          ? "No agent has written anything yet."
          : `${many(agents, "agent")} wrote ${many(view.lines.reduce((n, l) => n + l.count, 0), "record")}${talk > 0 ? ` and sent each other ${many(talk, "message")}` : ""}${view.total_ms !== null && view.total_ms !== undefined ? ` in ${timeText(view.total_ms)}` : ""}.`}
        {LIVE.has(view.status) && " They are still working."}
      </p>
      {total > 1 && !live && (
        <div className="log-replay">
          <button type="button" onClick={() => setShown(shown === null ? 1 : null)}>{shown === null ? "Watch it again" : "Show everything"}</button>
          {shown !== null && <progress max={total} value={shown} aria-label="How far the replay is" />}
          {shown !== null && <span className="muted">The same order, slowed down</span>}
        </div>
      )}
      <ol className="log-lines" aria-live="polite">
        {view.lines.slice(0, shown ?? undefined).map((l, i) => {
          const first = view.lines[i - 1]?.agent !== l.agent;
          return (
            <li key={i} className={`log-${l.kind.toLowerCase()}${first ? " log-first" : ""}`}>
              <span className="log-time">{timeText(l.after_ms)}</span>
              <span className="log-agent">{first ? agentName(l.agent) : ""}</span>
              <span className="log-text">
                {l.kind === "MESSAGE" && <strong>{agentName(l.agent)} to {agentName(l.to ?? "")}: </strong>}
                {lineText(l)}
              </span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
