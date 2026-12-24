// "Ask about this case": a question in everyday words, answered from what this case holds. Every line can carry its
// evidence, and the screen says who wrote it. The answer is text from the server and is rendered as text only.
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
  MODEL: "Worded by the model on this computer, numbers checked against the case",
  CALCULATED: "Calculated now from this case's figures",
  NOT_FOUND: "Nothing in this case answers it",
  REFUSED: "Questions only",
};

export function starters(blocked: boolean, hasPacket: boolean): string[] {
  if (!hasPacket) return ["What documents are missing?", "Why is there no grade?"];
  return blocked
    ? ["Why is it blocked?", "Who is in the money circle?", "What if the loan is 5 lakh?", "Show payments to Kavya Agencies"]
    : ["Summarise this case", "Who are the biggest customers?", "What if the loan is 40 lakh for 5 years?", "Can the free cash cover the EMI?"];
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
    const done = await client.askCase(caseId, asked).then((answer) => ({ answer }), (e: unknown) => ({ error: toApiError(e) }));
    setTurns((t) => t.map((x) => (x.id === id ? { ...x, ...done } : x)));
    setBusy(false);
    input.current?.focus();
  };

  return (
    <section className="ask" role="dialog" aria-labelledby="ask-title">
      <div className="ask-head">
        <h2 id="ask-title">Ask about this case</h2>
        <button type="button" onClick={onClose}>Close</button>
      </div>
      <div className="ask-talk" aria-live="polite">
        {turns.length === 0 && (
          <div className="ask-start">
            <p>Ask in your own words. It answers only from this case and shows where each answer comes from. It can't approve or change anything.</p>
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
                          <td className="mono">{r.way === "CR" ? "+" : "−"}{rupeesText(r.paise)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
                <p className="ask-by">{WRITTEN_BY[t.answer.how] ?? t.answer.how}{t.answer.dropped > 0 && `. ${t.answer.dropped} sentence of the model was thrown away by the check`}</p>
              </div>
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
