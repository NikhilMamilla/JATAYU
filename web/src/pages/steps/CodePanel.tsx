// "Idea and code": what a step does in one sentence, the values of this case, and beside it the code that did it.
// The code comes from the server, which reads it from the modules it is running (GET /engine/code).
import { useEffect, useState } from "react";

import type { ApiClient } from "../../api/client";
import type { CodeIdea, CodeView, ReviewPacket, WorkflowView } from "../../api/types";
import { ErrorNotice } from "../../components/common";
import { type ApiError, toApiError } from "../../errors";
import { thisCase } from "./thisCase";

export type CodeClient = Pick<ApiClient, "getCode">;

const TOKEN = /("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')|(#.*$)|\b(def|return|if|elif|else|for|while|in|not|and|or|is|None|True|False|with|as|from|import|raise|try|except|assert|continue|break|lambda|any|all)\b/g;

/** Keywords, texts and notes get their own look. Everything stays a text node: no HTML is ever built from code. */
export function colour(line: string): React.ReactNode[] {
  const out: React.ReactNode[] = [];
  let at = 0;
  for (const m of line.matchAll(TOKEN)) {
    if (m.index > at) out.push(line.slice(at, m.index));
    const kind = m[1] !== undefined ? "text" : m[2] !== undefined ? "note" : "word";
    out.push(<span key={m.index} className={`code-${kind}`}>{m[0]}</span>);
    at = m.index + m[0].length;
  }
  out.push(line.slice(at));
  return out;
}

function Code({ idea, whole }: { idea: CodeIdea; whole: boolean }) {
  const rows = idea.lines.map((text, i) => ({ no: idea.first_line + i, text }));
  const shown = whole ? rows : rows.filter((r) => r.no >= idea.mark_from && r.no <= idea.mark_to);
  const indent = whole ? 0 : Math.min(...shown.filter((r) => r.text.trim()).map((r) => r.text.length - r.text.trimStart().length));
  return (
    <pre className="code-lines" tabIndex={0} aria-label={`Code of ${idea.function}`}>
      {shown.map((r) => (
        <code key={r.no} className={whole && r.no >= idea.mark_from && r.no <= idea.mark_to ? "code-mark" : undefined}>
          <span className="code-no" aria-hidden="true">{r.no}</span>
          <span>{colour(r.text.slice(indent))}{"\n"}</span>
        </code>
      ))}
    </pre>
  );
}

export function CodePanel({ client, agent, workflow, packet }: { client: CodeClient; agent: string; workflow: WorkflowView; packet: ReviewPacket | null }) {
  const [view, setView] = useState<CodeView | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [at, setAt] = useState(0);
  const [whole, setWhole] = useState(false);
  useEffect(() => {
    let active = true;
    client.getCode().then((v) => active && setView(v)).catch((e: unknown) => active && setError(toApiError(e)));
    return () => {
      active = false;
    };
  }, [client]);
  if (error) return <ErrorNotice error={error} />;
  if (!view) return <p aria-live="polite">Reading the code…</p>;
  const ideas = view.agents.find((a) => a.agent === agent)?.ideas ?? [];
  const idea = ideas[at] ?? ideas[0];
  if (!idea) return <p className="step-lead">There is no code to show for this step.</p>;
  const values = thisCase(idea.idea_id, workflow, packet);
  return (
    <div className="code-panel">
      <div className="code-idea">
        <ul className="code-list">
          {ideas.map((i, n) => (
            <li key={i.idea_id}>
              <button type="button" aria-pressed={i === idea} onClick={() => { setAt(n); setWhole(false); }}>{i.title}</button>
            </li>
          ))}
        </ul>
        <p className="code-plain">{idea.plain}</p>
        {values.length > 0 && (
          <dl className="code-values">
            <dt className="code-values-head">In this case</dt>
            {values.map(([name, value]) => (
              <div key={name}>
                <dt>{name}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        )}
      </div>
      <div className="code-box">
        <div className="code-top">
          <span className="code-path">{idea.path.replace(/^src\/saakshya\//, "")}:{whole ? idea.first_line : idea.mark_from}</span>
          <button type="button" className="code-whole" aria-expanded={whole} onClick={() => setWhole(!whole)}>
            {whole ? "Only this part" : `Whole function (${idea.lines.length} lines)`}
          </button>
        </div>
        <Code idea={idea} whole={whole} />
        <p className="code-foot">Read from the running server, function <code>{idea.function}</code>, fingerprint {idea.sha256.slice(0, 12)}</p>
      </div>
    </div>
  );
}
