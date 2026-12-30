// "Idea and code": what a step does in one sentence, notes that light up their lines of the code, a small example, why it
// is done this way, and the values of this case.
// The code comes from the server, which reads it from the modules it is running (GET /engine/code).
import { useEffect, useRef, useState } from "react";

import type { ApiClient } from "../../api/client";
import type { CodeIdea, CodeView, ReviewPacket, WorkflowView } from "../../api/types";
import { ErrorNotice } from "../../components/common";
import { type ApiError, toApiError } from "../../errors";
import { thisCase } from "./thisCase";
import { Loader } from "../../ui";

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

type Lit = { from_line: number; to_line: number } | undefined;

function Code({ idea, whole, lit }: { idea: CodeIdea; whole: boolean; lit: Lit }) {
  const box = useRef<HTMLPreElement>(null);
  useEffect(() => {
    // Only the box moves, never the page.
    const line = box.current?.querySelector<HTMLElement>(".code-lit");
    if (box.current && line) box.current.scrollTop = Math.max(line.offsetTop - box.current.offsetTop - 60, 0);
  }, [idea, whole, lit]);
  const rows = idea.lines.map((text, i) => ({ no: idea.first_line + i, text }));
  const shown = whole ? rows : rows.filter((r) => r.no >= idea.mark_from && r.no <= idea.mark_to);
  const indent = whole ? 0 : Math.min(...shown.filter((r) => r.text.trim()).map((r) => r.text.length - r.text.trimStart().length));
  const look = (no: number) =>
    [whole && no >= idea.mark_from && no <= idea.mark_to && "code-mark", lit && no >= lit.from_line && no <= lit.to_line && "code-lit"].filter(Boolean).join(" ") || undefined;
  return (
    <pre ref={box} className="code-lines" tabIndex={0} aria-label={`Code of ${idea.function}`}>
      {shown.map((r) => (
        <code key={r.no} className={look(r.no)}>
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
  const [note, setNote] = useState(0);
  const [system, setSystem] = useState(false);
  useEffect(() => {
    let active = true;
    client.getCode().then((v) => active && setView(v)).catch((e: unknown) => active && setError(toApiError(e)));
    return () => {
      active = false;
    };
  }, [client]);
  if (error) return <ErrorNotice error={error} />;
  if (!view) return <Loader>Reading the code…</Loader>;
  const ideas = view.agents.find((a) => a.agent === (system ? "system" : agent))?.ideas ?? [];
  const idea = ideas[at];
  const go = (n: number) => { setAt(n); setWhole(false); setNote(0); };
  const values = idea ? thisCase(idea.idea_id, workflow, packet) : [];
  return (
    <div className="code-panel">
      <div className="code-bar">
        <div className="step-view" role="group" aria-label="Which pieces">
          <button type="button" aria-pressed={!system} onClick={() => { setSystem(false); go(0); }}>This step</button>
          <button type="button" aria-pressed={system} onClick={() => { setSystem(true); go(0); }}>The system</button>
        </div>
        {idea && (
          <div className="code-go">
            <button type="button" disabled={at === 0} onClick={() => go(at - 1)}>Previous piece</button>
            <span>{at + 1} of {ideas.length}</span>
            <button type="button" disabled={at === ideas.length - 1} onClick={() => go(at + 1)}>Next piece</button>
          </div>
        )}
      </div>
      {!idea ? <p className="step-lead">There is no code to show for this step.</p> : (
        <>
          <ol className="code-list" aria-label="Pieces">
            {ideas.map((i, n) => (
              <li key={i.idea_id}>
                <button type="button" aria-pressed={i === idea} onClick={() => go(n)}><span className="code-nr">{n + 1}</span>{i.title}</button>
              </li>
            ))}
          </ol>
          <p className="code-plain">{idea.plain}</p>
          <div className="code-main">
            <div>
              <h3 id="code-notes">Step by step</h3>
              <ol className="code-notes" aria-labelledby="code-notes">
                {idea.notes.map((n, i) => (
                  <li key={n.text}>
                    <button type="button" aria-pressed={i === note} onFocus={() => setNote(i)} onClick={() => setNote(i)}><span className="code-nr">{i + 1}</span>{n.text}</button>
                  </li>
                ))}
              </ol>
            </div>
            <div className="code-box">
              <div className="code-top">
                <span className="code-path">{idea.path.replace(/^src\/saakshya\//, "")}:{whole ? idea.first_line : idea.mark_from}</span>
                <button type="button" className="code-whole" aria-expanded={whole} onClick={() => setWhole(!whole)}>
                  {whole ? "Only this part" : `Whole function (${idea.lines.length} lines)`}
                </button>
              </div>
              <Code idea={idea} whole={whole} lit={idea.notes[note]} />
              <p className="code-foot">Read from the running server, function <code>{idea.function}</code>, fingerprint {idea.sha256.slice(0, 12)}</p>
            </div>
          </div>
          <div className="code-under">
            <dl className="code-values">
              <dt className="code-values-head">A small example, made up</dt>
              <div><dt>Goes in</dt><dd className="code-words">{idea.goes_in}</dd></div>
              <div><dt>Comes out</dt><dd className="code-words">{idea.comes_out}</dd></div>
            </dl>
            {values.length > 0 && (
              <dl className="code-values">
                <dt className="code-values-head">In this case</dt>
                {values.map(([name, value]) => (
                  <div key={name}><dt>{name}</dt><dd>{value}</dd></div>
                ))}
              </dl>
            )}
            <div className="code-why">
              <h3>Why we do it this way</h3>
              <p>{idea.why}</p>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
