// The helper at the bottom right of every page: questions about all cases, the lending rules, or how to use the app,
// typed or spoken. It only answers; the server refuses an order. Every answer says where it comes from.
import { useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";

import type { ApiClient } from "../api/client";
import type { HelperView } from "../api/types";
import { type ApiError, toApiError } from "../errors";
import { canListen, hush, listen, listensHere, localVoice, say } from "../lib/voice";
import { Icon } from "../ui";
import { ErrorNotice } from "./common";

interface Turn { id: number; question: string; answer?: HelperView; error?: ApiError }

export const FROM: Record<HelperView["how"], string> = {
  CASES: "Counted now from the stored cases",
  POLICY: "Found in the lending policy the agents use",
  HELP: "Found in the app's help",
  CASE: "From this one case",
  MODEL: "Worded by the model on this computer, numbers checked",
  NOT_FOUND: "Nothing was found",
  REFUSED: "Questions only",
};
const START = ["Which case is the riskiest?", "What should I do next?", "What is the minimum credit score?", "How do I upload documents?"];
const START_CASE = ["Tell me about this case", "Why is it blocked?", "What is the maximum loan amount?", "Which case is the riskiest?"];

/** The case whose page is open, from the address. */
export function caseHere(path: string): string | undefined {
  const id = /^\/cases\/([A-Za-z0-9-]+)/.exec(path)?.[1];
  return id === "new" ? undefined : id;
}

export function Helper({ client }: { client: Pick<ApiClient, "askHelper"> }) {
  const path = useLocation().pathname;
  const caseId = caseHere(path);
  const [open, setOpen] = useState(false);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [mic, setMic] = useState<"off" | "ask" | "on">("off");
  const [here, setHere] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [aloud, setAloud] = useState(false);
  const allowed = useRef(false);
  const stop = useRef<() => void>(() => {});
  const input = useRef<HTMLInputElement>(null);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { if (open) input.current?.focus(); }, [open]);
  useEffect(() => { void end.current?.scrollIntoView?.({ block: "end" }); }, [turns, mic]);
  useEffect(() => () => { stop.current(); hush(); }, []);

  const ask = async (question: string) => {
    const asked = question.trim();
    if (busy || asked.length < 2) return;
    const id = turns.length;
    setBusy(true);
    setText("");
    setTurns((t) => [...t, { id, question: asked }]);
    const done = await client.askHelper(asked, caseId).then((answer) => ({ answer }), (e: unknown) => ({ error: toApiError(e) }));
    setTurns((t) => t.map((x) => (x.id === id ? { ...x, ...done } : x)));
    setBusy(false);
    if (aloud && "answer" in done) say(done.answer.lines.map((l) => l.text).join(" "));
  };

  const start = () => {
    allowed.current = true;
    setNote(null);
    setMic("on");
    setAloud(localVoice() !== null); // somebody who speaks wants to hear the answer
    hush();
    let last = "";
    stop.current = listen(
      here,
      (words, final) => { setText(words); if (final) last = words; },
      (problem) => { setMic("off"); setNote(problem); if (last) void ask(last); },
    );
  };
  const press = async () => {
    if (mic === "on") return stop.current();
    if (allowed.current) return start();
    setHere(await listensHere());
    setMic("ask");
  };
  const close = () => { stop.current(); hush(); setMic("off"); setOpen(false); };

  if (!open) {
    return (
      <button type="button" className={path === "/desk" ? "helper-open helper-named" : "helper-open"} onClick={() => setOpen(true)}>
        <Icon name="circle-help" size={24} /> <span>Ask Saakshya</span>
      </button>
    );
  }
  return (
    <section className="helper" role="dialog" aria-labelledby="helper-title" onKeyDown={(e) => e.key === "Escape" && close()}>
      <div className="helper-head">
        <h2 id="helper-title">Ask Saakshya</h2>
        {localVoice() && (
          <label><input type="checkbox" checked={aloud} onChange={(e) => { setAloud(e.target.checked); hush(); }} /> Read answers aloud</label>
        )}
        <button type="button" onClick={close} aria-label="Close the helper"><Icon name="x" /></button>
      </div>
      <div className="helper-talk" aria-live="polite">
        {turns.length === 0 && (
          <div className="helper-start">
            <p>Ask about {caseId ? "this case, " : ""}your cases, a lending rule, or how to use this app.</p>
            {(caseId ? START_CASE : START).map((q) => <button key={q} type="button" onClick={() => void ask(q)}>{q}</button>)}
          </div>
        )}
        {turns.map((t) => (
          <div key={t.id} className="helper-turn">
            <p className="helper-q">{t.question}</p>
            {!t.answer && !t.error && <p className="helper-by"><Icon name="loader-circle" /> Looking</p>}
            {t.error && <ErrorNotice error={t.error} />}
            {t.answer && (
              <div className={`helper-a helper-${t.answer.how.toLowerCase()}`}>
                {t.answer.lines.map((l, i) => (
                  <p key={i}>{l.link?.startsWith("/") ? (t.answer?.how === "CASES" ? <Link to={l.link}>{l.text}</Link> : <>{l.text} <Link to={l.link}>Show me</Link></>) : l.text}</p>
                ))}
                {t.answer.case_id && t.answer.case_id !== caseId && <p><Link className="btn" to={`/cases/${encodeURIComponent(t.answer.case_id)}`}>Open the case</Link></p>}
                <p className="helper-by">{FROM[t.answer.how]}{t.answer.dropped > 0 && ". One sentence of the model did not pass the check and was left out"}</p>
              </div>
            )}
          </div>
        ))}
        {mic === "ask" && (
          <div className="helper-voice" role="alertdialog" aria-label="Before the microphone opens">
            <p>{here ? "Your voice is turned into text on this computer. The sound does not leave it." : "This browser sends the sound to its own speech service on the internet to turn it into text. Don't say a customer's private details."}</p>
            <button type="button" className="btn-main" onClick={start}>Start speaking</button> <button type="button" onClick={() => setMic("off")}>Type instead</button>
          </div>
        )}
        {mic === "on" && <p className="helper-hear"><span aria-hidden="true" /> Listening. Ask your question.</p>}
        {note && <p className="helper-by" role="status">{note}</p>}
        <div ref={end} />
      </div>
      <form className="helper-form" onSubmit={(e) => { e.preventDefault(); void ask(text); }}>
        <label className="sr-only" htmlFor="helper-text">Your question</label>
        <input id="helper-text" ref={input} value={text} maxLength={400} autoComplete="off" placeholder="Type or speak" onChange={(e) => setText(e.target.value)} />
        {canListen() && (
          <button type="button" className={mic === "on" ? "helper-mic helper-mic-on" : "helper-mic"} aria-pressed={mic === "on"} disabled={busy} onClick={() => void press()}>{mic === "on" ? "Stop" : "Speak"}</button>
        )}
        <button type="submit" className="btn-main" disabled={busy || text.trim().length < 2}>Ask</button>
      </form>
    </section>
  );
}
