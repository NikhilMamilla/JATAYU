// Hetu, "the reason": a question in everyday words about this case, answered from what this case holds. Every line can
// carry its evidence, and the screen says who wrote it. The answer is text from the server and is rendered as text only.
// It takes the place of the case page, which keeps its state behind it: the questions on the left, one answer on the right.
// A question that was asked stays on the left, and a click on it shows its answer again.
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";

import type { ApiClient } from "../api/client";
import type { AnswerView, CaseDetail } from "../api/types";
import { BackLink } from "../components/BackLink";
import { ErrorNotice, StatusChip } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { Icon } from "../ui";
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

/** "See 6 proof rows", "See 2 sources". */
function proofText(ids: readonly string[]): string {
  const noun = evidenceWord(ids) === "transaction" ? "proof row" : "source";
  return `See ${ids.length} ${noun}${ids.length === 1 ? "" : "s"}`;
}

export function AskPanel({ detail, client, questions, onEvidence, onClose, hidden = false }: { detail: Pick<CaseDetail, "case_id" | "applicant_label" | "status">; client: AskClient; questions: string[]; onEvidence: (ids: string[]) => void; onClose: () => void; hidden?: boolean }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [shownId, setShownId] = useState<number | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const opener = useRef<HTMLElement | null>(null);
  useLayoutEffect(() => {
    if (!opener.current && document.activeElement instanceof HTMLElement) opener.current = document.activeElement;
    document.documentElement.scrollTop = 0;
    input.current?.focus({ preventScroll: true });
  }, []);
  const close = useRef(() => {});
  close.current = () => {
    flushSync(onClose); // the page is back before its button can take the focus
    if (opener.current?.isConnected) opener.current.focus();
  };
  useEffect(() => {
    if (hidden) return;
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && close.current();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [hidden]);

  const shown = turns.find((t) => t.id === shownId);
  const ask = async (question: string) => {
    const asked = question.trim();
    if (busy || asked.length < 2) return;
    const id = turns.length;
    setBusy(true);
    setText("");
    setTurns((t) => [...t, { id, question: asked }]);
    setShownId(id);
    const about = shown?.answer?.about; // what "which date?" or "why is that?" points to
    const done = await (about ? client.askCase(detail.case_id, asked, about) : client.askCase(detail.case_id, asked)).then((answer) => ({ answer }), (e: unknown) => ({ error: toApiError(e) }));
    setTurns((t) => t.map((x) => (x.id === id ? { ...x, ...done } : x)));
    setBusy(false);
    input.current?.focus();
  };
  /** A question on the left: its answer again when there is one, otherwise it is asked. */
  const choose = (question: string) => {
    const before = [...turns].reverse().find((t) => t.question === question && t.answer);
    if (before) setShownId(before.id);
    else void ask(question);
  };
  const list = [...new Set([...questions, ...turns.map((t) => t.question)])];
  const answer = shown?.answer;

  return (
    <section className="ask" aria-labelledby="ask-title" hidden={hidden}>
      <div className="case-head">
        <BackLink />
        <h1 className="case-title">
          <span className="case-name" title={detail.applicant_label ?? undefined}>{detail.applicant_label ?? detail.case_id}</span>{" "}
          <span className="case-id">{detail.case_id}</span>
        </h1>
        <StatusChip status={detail.status} />
        <div className="case-actions">
          <button type="button" onClick={() => close.current()}>Close Hetu</button>
        </div>
      </div>
      <div className="ask-grid">
        <section className="ask-card" aria-labelledby="ask-title">
          <h2 id="ask-title">Hetu <small>the reason</small></h2>
          <div className="ask-body">
            <p className="ask-note">I answer only from this case, and I never use the internet. I cannot approve or change anything.</p>
            <div className="ask-list">
              {list.map((q) => (
                <button key={q} type="button" className="ask-question" aria-pressed={shown?.question === q} disabled={busy} onClick={() => choose(q)}>{q}</button>
              ))}
            </div>
            <form className="ask-form" onSubmit={(e) => { e.preventDefault(); void ask(text); }}>
              <label className="sr-only" htmlFor="ask-text">Your question</label>
              <input id="ask-text" ref={input} value={text} maxLength={400} autoComplete="off" placeholder="Or type: who paid them in June?" onChange={(e) => setText(e.target.value)} />
              <button type="submit" className="btn-main" disabled={busy || text.trim().length < 2}>Ask</button>
            </form>
          </div>
        </section>
        <section className="ask-card" aria-labelledby="ask-answer">
          <h2 id="ask-answer">Answer</h2>
          <div className="ask-body" aria-live="polite">
            {!shown && <p className="ask-note">I explain this case. Ask me why.</p>}
            {shown && <h3 className="ask-q">{shown.question}</h3>}
            {shown?.error && <ErrorNotice error={shown.error} />}
            {shown && !answer && !shown.error && <p className="ask-note ask-wait"><Icon name="loader-circle" /> Looking in this case</p>}
            {answer && (
              <div className={`ask-a ask-${answer.how.toLowerCase()}`}>
                {answer.lines.map((l, i) => (
                  <div key={i} className="ask-line">
                    <p>{l.text}</p>
                    {l.ev_ids.length > 0 && <button type="button" className="ask-proof" onClick={() => onEvidence(l.ev_ids)}>{proofText(l.ev_ids)}</button>}
                  </div>
                ))}
                {(answer.rows ?? []).length > 0 && (
                  <>
                    <table className="ask-rows">
                      <thead><tr><th>Date</th><th>Name on the bank row</th><th>Money in (+) or out (−)</th></tr></thead>
                      <tbody>
                        {(answer.rows ?? []).map((r) => (
                          <tr key={r.ev_id}>
                            <td>{day(r.date)}</td>
                            <td><button type="button" className="ask-row" title={r.text} onClick={() => onEvidence([r.ev_id])}>{r.party}</button></td>
                            <td className="mono">{r.way === "in" ? "+" : "−"}{rupeesText(r.paise)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    <p className="ask-note">Click a name to open that page with the row marked.</p>
                  </>
                )}
                <p className="ask-note ask-by">{WRITTEN_BY[answer.how] ?? answer.how}{answer.dropped > 0 && `. ${answer.dropped} sentence of the model was thrown away by the check`}</p>
              </div>
            )}
            {shown && (answer?.next ?? []).length > 0 && (
              <div className="ask-next">{(answer?.next ?? []).map((q) => <button key={q} type="button" disabled={busy} onClick={() => void ask(q)}>{q}</button>)}</div>
            )}
          </div>
        </section>
      </div>
    </section>
  );
}

/** The button that opens it, for the case page and the steps page. */
export function AskButton({ onOpen }: { onOpen: () => void }) {
  return (
    <button type="button" className="ask-open btn-main" onClick={onOpen}>
      <Icon name="circle-help" /> Ask about this case
    </button>
  );
}
