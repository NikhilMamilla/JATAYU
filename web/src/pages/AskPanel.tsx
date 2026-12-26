// Hetu, "The reason": a question in everyday words about this case, answered from what this case holds. Every line can
// carry its evidence, and the screen says who wrote it. The answer is text from the server and is rendered as text only.
import { useEffect, useRef, useState } from "react";

import type { ApiClient } from "../api/client";
import type { AnswerView } from "../api/types";
import { ErrorNotice } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { Icon, SourceChip } from "../ui";
import { rupeesText } from "./case/MoneyCircle";
import { evidenceWord } from "./EvidencePanel";

export type AskClient = Pick<ApiClient, "askCase">;

interface Turn {
  id: number;
  question: string;
  answer?: AnswerView;
  error?: ApiError;
}

export const WRITTEN_BY: Readonly<Record<string, string>> = {
  FACTS: "From this case's stored results",
  ASKS: "A question back to you",
  MODEL: "Worded by the model on this computer, numbers checked against the case",
  CALCULATED: "Calculated now from this case's figures",
  NOT_FOUND: "Nothing in this case answers it",
  REFUSED: "Questions only",
};

/** The first four questions for each state of a case. The server has the same four, and a test keeps them alike. */
const STARTERS = {
  blocked: ["Why is it blocked?", "Why is the grade what it is?", "Did any page look edited?", "What should I tell the customer now?"],
  ready: ["Summarise this in 2 lines", "Why is the grade what it is?", "Can they repay if sales fall by 10%?", "Who are the biggest customers?"],
  papers: ["What stops this loan?", "Which papers are missing?", "How much did they ask for?", "What should I tell the customer now?"],
  decided: ["Why was it decided this way?", "Summarise this in 2 lines", "What should I tell the customer now?", "Why is the grade what it is?"],
};

export function starters(status: string, blocked: boolean, hasPacket: boolean): string[] {
  if (["APPROVED", "REJECTED", "SENT_BACK"].includes(status)) return STARTERS.decided;
  return !hasPacket ? STARTERS.papers : blocked ? STARTERS.blocked : STARTERS.ready;
}

const day = (iso: string) => iso.split("-").reverse().join("-");

export function AskPanel({ caseId, client, questions, onEvidence, onClose }: { caseId: string; client: AskClient; questions: string[]; onEvidence: (ids: string[]) => void; onClose: () => void }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    input.current?.focus();
  }, []);
  useEffect(() => {
    void end.current?.scrollIntoView?.({ block: "end" }); // newer browsers return a promise: never hand it to React
  }, [turns]);

  const ask = async (question: string) => {
    const asked = question.trim();
    if (busy || asked.length < 2) return;
    const id = turns.length;
    setBusy(true);
    setText("");
    setTurns((t) => [...t, { id, question: asked }]);
    const about = turns.at(-1)?.answer?.about; // what "which date?" or "why is that?" points to
    const done = await (about ? client.askCase(caseId, asked, about) : client.askCase(caseId, asked)).then((answer) => ({ answer }), (e: unknown) => ({ error: toApiError(e) }));
    setTurns((t) => t.map((x) => (x.id === id ? { ...x, ...done } : x)));
    setBusy(false);
    input.current?.focus();
  };

  return (
    <section className="ask" role="dialog" aria-labelledby="ask-title">
      <div className="ask-head">
        <h2 id="ask-title">Hetu <small>The reason</small></h2>
        <button type="button" onClick={onClose}>Close</button>
      </div>
      <div className="ask-talk" aria-live="polite">
        {turns.length === 0 && (
          <div className="ask-start">
            <p>I explain this case. Ask me why.</p>
            <p className="ask-by">I answer only from this case, and I never use the internet. I can't approve or change anything.</p>
            {questions.map((q) => (
              <button key={q} type="button" onClick={() => void ask(q)}>{q}</button>
            ))}
          </div>
        )}
        {turns.map((t) => (
          <div key={t.id} className="ask-turn">
            <p className="ask-q">{t.question}</p>
            {t.error && <ErrorNotice error={t.error} />}
            {!t.answer && !t.error && <p className="ask-wait"><Icon name="loader-circle" /> Looking in this case</p>}
            {t.answer && (
              <div className={`ask-a ask-${t.answer.how.toLowerCase()}`}>
                {t.answer.lines.map((l, i) => (
                  <p key={i}>
                    {l.text} {l.ev_ids.length > 0 && <SourceChip evIds={l.ev_ids} noun={evidenceWord(l.ev_ids)} onOpen={onEvidence} />}
                  </p>
                ))}
                {(t.answer.rows ?? []).length > 0 && (
                  <table className="ask-rows">
                    <tbody>
                      {(t.answer.rows ?? []).map((r) => (
                        <tr key={r.ev_id}>
                          <td>{day(r.date)}</td>
                          <td><button type="button" className="ask-row" title={r.text} onClick={() => onEvidence([r.ev_id])}>{r.party}</button></td>
                          <td className="mono">{r.way === "in" ? "+" : "−"}{rupeesText(r.paise)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
                <p className="ask-by">{WRITTEN_BY[t.answer.how] ?? t.answer.how}{t.answer.dropped > 0 && `. ${t.answer.dropped} sentence of the model was thrown away by the check`}</p>
              </div>
            )}
            {t.id === turns.length - 1 && (t.answer?.next ?? []).length > 0 && (
              <div className="ask-next">{(t.answer?.next ?? []).map((q) => <button key={q} type="button" disabled={busy} onClick={() => void ask(q)}>{q}</button>)}</div>
            )}
          </div>
        ))}
        <div ref={end} />
      </div>
      <form className="ask-form" onSubmit={(e) => { e.preventDefault(); void ask(text); }}>
        <label className="sr-only" htmlFor="ask-text">Your question</label>
        <input id="ask-text" ref={input} value={text} maxLength={400} autoComplete="off" placeholder="For example: who paid them in June?" onChange={(e) => setText(e.target.value)} />
        <button type="submit" className="btn-main" disabled={busy || text.trim().length < 2}>Ask</button>
      </form>
    </section>
  );
}

/** The button and the panel together, for the case page and the steps page. */
export function AskCase(props: Omit<Parameters<typeof AskPanel>[0], "onClose">) {
  const [open, setOpen] = useState(false);
  if (open) return <AskPanel {...props} onClose={() => setOpen(false)} />;
  return (
    <button type="button" className="ask-open btn-main" onClick={() => setOpen(true)}>
      <Icon name="circle-help" /> Ask about this case
    </button>
  );
}
