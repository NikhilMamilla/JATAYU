// Sarathi, the guide at the bottom right of every page: how the app works, what a word means, how to say something to a
// customer, the cases and the lending rules; typed or spoken. It only answers; the server refuses an order. Every answer
// says where it comes from. A general question may go to an online model; the server keeps what is about a customer.
import { useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";

import type { ApiClient } from "../api/client";
import type { GuideSwitchView, HelperView, PageKey } from "../api/types";
import { type ApiError, toApiError } from "../errors";
import { canListen, hush, listen, listensHere, localVoice, say } from "../lib/voice";
import { Icon } from "../ui";
import { ErrorNotice } from "./common";

interface Turn { id: number; question: string; answer?: HelperView; error?: ApiError }

export const FROM: Record<HelperView["how"], string> = {
  CASES: "Counted now from the stored cases",
  POLICY: "Found in the lending policy the agents use",
  HELP: "Found in the app's help",
  CASE: "From this one case, answered the way Hetu does",
  MODEL: "Worded by the model on this computer, numbers checked",
  NOT_FOUND: "Nothing was found",
  REFUSED: "Questions only",
  ONLINE: "General answer from an online model. Not from your cases. Check it before you use it.",
  STAYS: "Nothing was sent to the internet",
};
const REST = "I can still help with the app, the words and our rules.";
const NEEDS_NET = `My wider answers need the internet. ${REST}`;
const WIDER: Record<HelperView["wider"], string> = {
  "": "",
  NOT_SET_UP: NEEDS_NET,
  NO_ANSWER: NEEDS_NET,
  OFF: `The admin switched my wider answers off. ${REST}`,
  LIMIT: `I have asked enough wider questions for now. Try again later. ${REST}`,
};
const START: Record<PageKey, string[]> = {
  desk: ["What should I do next?", "Which case is the riskiest?", "What is this page?", "What does cover mean?"],
  cases: ["Which case is the riskiest?", "How do I create a case?", "What does the grade mean?", "What does blocked mean?"],
  new: ["Which papers do I need?", "What happens after I upload?", "What is this page?", "What is the maximum loan amount?"],
  case: ["Tell me about this case", "What does sent back mean?", "What does the Ask about this case button do?", "How do I tell a customer that a paper is missing?"],
  steps: ["What is this page?", "What does an agent do?", "What is an objection?", "Tell me about this case"],
  upload: ["Which papers do I need?", "What is a GST return?", "What is a bureau report?", "What happens after I upload?"],
  sanctions: ["What is this list?", "What is a practice ledger?", "What does EMI mean?", "How many cases are approved?"],
  audit: ["What is this page?", "Who can read the audit trail?", "What does the Check now button do?", "What should I do next?"],
  try: ["What is this page?", "What is circular trading?", "What is window dressing?", "Which tricks can the agents catch?"],
  engine: ["What is this page?", "What is the minimum credit score?", "What does DSCR mean?", "What is the maximum loan amount?"],
  compare: ["What is this page?", "Which case is the riskiest?", "What does the grade mean?", "What does cover mean?"],
  log: ["What is this page?", "What does an agent do?", "Tell me about this case", "What should I do next?"],
};
/** On a page the guide does not know (Settings): questions about the rules, not about the page. */
const ELSEWHERE = ["What is the minimum credit score?", "What is the maximum loan amount?", "Who can read the audit trail?", "What does cover mean?"];

/** The page that is open, from the address. */
export function pageHere(path: string): PageKey | undefined {
  const [first, id, tab] = path.split("/").slice(1);
  if (first === "cases") return !id ? "cases" : id === "new" ? "new" : tab === "steps" || tab === "upload" || tab === "log" ? tab : "case";
  return (["desk", "compare", "sanctions", "audit", "try", "engine"] as const).find((p) => p === first);
}

/** The case whose page is open, from the address. */
export function caseHere(path: string): string | undefined {
  const id = /^\/cases\/([A-Za-z0-9-]+)/.exec(path)?.[1];
  return id === "new" ? undefined : id;
}

/** A line about one case, as the server words it: "Name: ₹20,00,000, grade E, blocked." Any other line stays a sentence. */
export function caseParts(line: { text: string; link?: string | null }) {
  const m = /^(.+): (₹[\d,.]+)(?:, grade ([A-Z]))?, ([a-z ]+)\.$/.exec(line.text);
  const id = caseHere(line.link ?? "");
  return m && id ? { id, name: m[1], amount: m[2], grade: m[3], state: m[4] } : null;
}

function Line({ line, how, path }: { line: HelperView["lines"][number]; how: HelperView["how"]; path: string }) {
  if (!line.link?.startsWith("/")) return <p>{line.text}</p>;
  if (how !== "CASES") return line.link === path ? <p>{line.text}</p> : <><p>{line.text}</p><p><Link className="btn" to={line.link}>Take me there <Icon name="chevron-right" /></Link></p></>;
  const row = caseParts(line);
  if (!row) return <Link className="helper-row helper-row-text" to={line.link}>{line.text}</Link>;
  return (
    <Link className="helper-row" to={line.link} aria-label={line.text}>
      <span><strong>{row.name}</strong><small>{row.id}</small></span><span>{row.amount}</span><span>{row.grade ? `Grade ${row.grade}` : ""}</span><span className={row.state === "blocked" ? "helper-stop" : undefined}>{row.state}</span>
    </Link>
  );
}

export function Helper({ client, admin }: { client: Pick<ApiClient, "askHelper" | "getGuide" | "setGuide">; admin: boolean }) {
  const path = useLocation().pathname;
  const caseId = caseHere(path);
  const page = pageHere(path);
  const [open, setOpen] = useState(false);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [mic, setMic] = useState<"off" | "ask" | "on">("off");
  const [here, setHere] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [aloud, setAloud] = useState(false);
  const [about, setAbout] = useState(false);
  const [wider, setWider] = useState<GuideSwitchView | null>(null);
  const allowed = useRef(false);
  const stop = useRef<() => void>(() => {});
  const input = useRef<HTMLInputElement>(null);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { if (open) input.current?.focus(); }, [open]);
  useEffect(() => { void end.current?.scrollIntoView?.({ block: "end" }); }, [turns, mic]);
  useEffect(() => () => { stop.current(); hush(); }, []);

  const explain = () => {
    setAbout(!about);
    if (!about) void client.getGuide().then(setWider, () => setWider(null));
  };
  const ask = async (question: string) => {
    const asked = question.trim();
    if (busy || asked.length < 2) return;
    const id = turns.length;
    setBusy(true);
    setText("");
    setTurns((t) => [...t, { id, question: asked }]);
    const done = await client.askHelper(asked, caseId, page).then((answer) => ({ answer }), (e: unknown) => ({ error: toApiError(e) }));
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

  /** Said once: at the first answer that has this reason. */
  const note1 = (t: Turn) => (t.answer?.wider && turns.find((x) => x.answer?.wider === t.answer?.wider)?.id === t.id ? WIDER[t.answer.wider] : "");

  if (!open) {
    return (
      <button type="button" className="helper-open" aria-label="Sarathi" title="Sarathi" onClick={() => setOpen(true)}>
        <Icon name="circle-help" size={24} />
      </button>
    );
  }
  return (
    <section className="helper" role="dialog" aria-labelledby="helper-title" onKeyDown={(e) => e.key === "Escape" && close()}>
      <div className="helper-head">
        <div><h2 id="helper-title">Sarathi</h2><small>Your guide</small></div>
        <button type="button" onClick={explain} aria-expanded={about}>Who is Sarathi?</button>
        {localVoice() && (
          <button type="button" className="helper-aloud" aria-pressed={aloud} onClick={() => { setAloud(!aloud); hush(); }}>Read aloud: {aloud ? "on" : "off"}</button>
        )}
        <button type="button" className="helper-x" onClick={close} aria-label="Close the helper"><Icon name="x" /></button>
      </div>
      <div className="helper-talk" aria-live="polite">
        {about && (
          <div className="helper-about">
            <p>Sarathi means charioteer. In the Mahabharata, Krishna guides the chariot and Arjuna decides. Here I guide, and you decide.</p>
            {wider && <p>{!wider.set_up ? NEEDS_NET : wider.on ? "For general questions I can ask an online model. Questions about your customers stay here. Please don't write a person's name in a general question." : WIDER.OFF}</p>}
            {wider && admin && (
              <label><input type="checkbox" checked={wider.on} onChange={(e) => void client.setGuide(e.target.checked).then(setWider, () => setNote("That did not work. Try again."))} /> Wider answers for everybody<span aria-hidden="true">: {wider.on ? "on" : "off"}</span></label>
            )}
          </div>
        )}
        {turns.length === 0 && !about && (
          <div className="helper-start">
            <h3>Ask me about your work</h3>
            <p>How this app works, what a word means, or how to say something to a customer.</p>
            {(page ? START[page] : ELSEWHERE).map((q) => <button key={q} type="button" onClick={() => void ask(q)}>{q} <Icon name="arrow-right" size={18} /></button>)}
          </div>
        )}
        {turns.map((t) => (
          <div key={t.id} className="helper-turn">
            <p className="helper-q">{t.question}</p>
            {!t.answer && !t.error && <p className="helper-by"><Icon name="loader-circle" /> Looking</p>}
            {t.error && <ErrorNotice error={t.error} />}
            {t.answer && (
              <div className={`helper-a helper-${t.answer.how.toLowerCase()}`}>
                <p className="helper-from">{FROM[t.answer.how]}{t.answer.dropped > 0 && ". One sentence of the model did not pass the check and was left out"}</p>
                {t.answer.lines.map((l, i) => <Line key={i} line={l} how={(t.answer as HelperView).how} path={path} />)}
                {t.answer.case_id && t.answer.case_id !== caseId && <p><Link className="btn" to={`/cases/${encodeURIComponent(t.answer.case_id)}`}>Open the case <Icon name="chevron-right" /></Link></p>}
                {note1(t) && <p className="helper-by">{note1(t)}</p>}
              </div>
            )}
          </div>
        ))}
        {mic === "ask" && (
          <div className="helper-voice" role="alertdialog" aria-label="Before the microphone opens">
            <h3>Before the microphone opens</h3>
            <p>{here ? "Your voice is turned into text on this computer. The sound does not leave it." : "This browser sends the sound to its own speech service on the internet to turn it into text. Don't say a customer's private details."}</p>
            <button type="button" className="btn-main" onClick={start}>Start speaking</button> <button type="button" onClick={() => setMic("off")}>Type instead</button>
          </div>
        )}
        {mic === "on" && <p className="helper-hear"><span className="helper-bars" aria-hidden="true"><i /><i /><i /><i /><i /></span> Listening. Ask your question.</p>}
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
        <p>I only answer. I never approve or change anything.</p>
      </form>
    </section>
  );
}
