// "Tell the customer": the one place for a message to the customer. The server writes the drafts from fixed sentences;
// the officer picks a language, may change every word, presses Send and says yes again. An analyst only reads what was
// sent. The address and the text are never logged or kept in the browser.
import { useCallback, useEffect, useState } from "react";

import type { ApiClient } from "../../api/client";
import type { ContactView, MessageBoxView } from "../../api/types";
import { ErrorNotice } from "../../components/common";
import { ConfirmBox } from "../../components/ConfirmBox";
import { type ApiError, toApiError } from "../../errors";
import { isEmail, WRONG_EMAIL } from "../../lib/email";
import { useIdempotencyKey } from "../../lib/idempotency";
import { Icon } from "../../ui";

export type MessageClient = Pick<ApiClient, "getMessageBox" | "setContact" | "sendMessage">;
type Lang = MessageBoxView["drafts"][number]["language"];
type Sent = MessageBoxView["messages"][number];
type Words = { subject: string; text: string };

const LANGS: { id: Lang; button: string; name: string }[] = [
  { id: "en", button: "English", name: "English" },
  { id: "te", button: "తెలుగు", name: "Telugu" },
  { id: "hi", button: "हिन्दी", name: "Hindi" },
];
const nameOf = (lang: Lang) => LANGS.find((l) => l.id === lang)?.name ?? lang;

function whenText(iso: string): string {
  const day = new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
  return `${day}, ${new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}`;
}

/** The words of the list that are in the text, each at the start of a word. */
export function wordsThatWarn(text: string, list: readonly string[]): string[] {
  const all = ` ${text.toLowerCase()}`;
  return list.filter((w) => {
    const word = w.toLowerCase();
    for (let at = all.indexOf(word); at > 0; at = all.indexOf(word, at + 1)) if (!/[\p{L}\p{M}\p{N}]/u.test(all[at - 1] ?? "")) return true;
    return false;
  });
}

/** `none`: what to say when there is nothing to show, where an empty place would look broken. */
export function MessageBox({ caseId, client, none }: { caseId: string; client: MessageClient; none?: string }) {
  const [box, setBox] = useState<MessageBoxView | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [again, setAgain] = useState(false);
  const load = useCallback(async () => setBox(await client.getMessageBox(caseId)), [client, caseId]);
  useEffect(() => {
    let active = true;
    client.getMessageBox(caseId).then((b) => active && setBox(b), (e: unknown) => active && setError(toApiError(e)));
    return () => { active = false; };
  }, [client, caseId]);
  if (error) return <ErrorNotice error={error} />;
  if (!box) return null;
  const shown = box.messages.filter((m) => m.state !== "FAILED"); // a failed one says so when it fails
  const told = shown.some((m) => m.state === "SENT");
  const canWrite = box.can_send && box.kind !== null && box.drafts.length > 0;
  if (!canWrite && shown.length === 0) return none ? <p className="muted">{none}</p> : null;
  return (
    <section className="box message-box" aria-labelledby="message-title">
      <div className="message-head">
        <h2 id="message-title" className="box-title">Tell the customer</h2>
        {canWrite && <p className="muted">{box.kind === "PAPERS" || box.kind === "SENT_BACK" ? "This asks for papers. It is not a decision." : "This tells them the decision."}</p>}
      </div>
      {shown.map((m) => <Told key={m.message_id} message={m} />)}
      {canWrite && (!told || again) && <Write box={box} caseId={caseId} client={client} onDone={async (ok) => { if (ok) setAgain(false); await load().catch(() => undefined); }} onAddress={(saved) => setBox({ ...box, ...saved })} />}
      {canWrite && told && !again && <p><button type="button" className="linklike" onClick={() => setAgain(true)}>Write another message</button></p>}
    </section>
  );
}

function Told({ message: m }: { message: Sent }) {
  if (m.state !== "SENT") return <p className="warn" role="note">{m.note} <span className="muted">Written on {whenText(m.at)} by {m.by_name ?? "a user"}, in {nameOf(m.language)}.</span></p>;
  return (
    <div className="message-told">
      <span className="message-tick" aria-hidden="true"><Icon name="check" size={24} /></span>
      <p><strong>Sent on {whenText(m.at)} by {m.by_name ?? "a user"}, in {nameOf(m.language)}</strong> <span className="muted">to {m.to}</span></p>
      <details>
        <summary>Read what was sent</summary>
        <p className="message-subject" lang={m.language}>{m.subject}</p>
        <p className="message-text" lang={m.language}>{m.text}</p>
      </details>
    </div>
  );
}

function Write({ box, caseId, client, onDone, onAddress }: { box: MessageBoxView; caseId: string; client: MessageClient; onDone: (sent: boolean) => Promise<void>; onAddress: (saved: ContactView) => void }) {
  const { key, reset } = useIdempotencyKey();
  const [lang, setLang] = useState<Lang>("en");
  const [reason, setReason] = useState(box.reason ?? null);
  const [typed, setTyped] = useState<Record<string, Words>>({}); // what the officer changed, for each language and reason
  const [asking, setAsking] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [copied, setCopied] = useState(false);
  const draft = box.drafts.find((d) => d.language === lang && (d.reason ?? null) === reason);
  const place = `${lang} ${reason ?? ""}`;
  const now: Words = typed[place] ?? { subject: draft?.subject ?? "", text: draft?.text ?? "" };
  const change = (more: Partial<Words>) => {
    setTyped({ ...typed, [place]: { ...now, ...more } });
    setAsking(false);
    setCopied(false);
    reset(); // another text is another message
  };
  const other = () => { setAsking(false); setCopied(false); setNote(null); reset(); };
  const warns = wordsThatWarn(`${now.subject} ${now.text}`, box.warn_words);
  const email = box.email ?? null;

  async function send() {
    if (email === null) return;
    setError(null);
    setNote(null);
    try {
      const done = await client.sendMessage(caseId, { to: email, language: lang, subject: now.subject, text: now.text }, key);
      reset();
      setAsking(false);
      if (!done.sent) setNote(done.note ?? null);
      await onDone(done.sent);
    } catch (err: unknown) {
      const problem = toApiError(err);
      if (!problem.retryable) reset(); // after a lost answer the same key asks what happened
      setAsking(false);
      setError(problem);
    }
  }

  return (
    <div className="message-write">
      <Address email={email} caseId={caseId} client={client} onSaved={(saved) => { other(); onAddress(saved); }} />
      <div className="message-row">
        <span className="message-label">Language</span>
        <div className="message-langs" role="group" aria-label="Language">
          {LANGS.map((l) => <button key={l.id} type="button" lang={l.id} aria-pressed={lang === l.id} onClick={() => { setLang(l.id); other(); }}>{l.button}</button>)}
        </div>
      </div>
      {box.reasons.length > 0 && (
        <div className="message-row">
          <label className="message-label" htmlFor="message-reason">Main reason</label>
          <select id="message-reason" value={reason ?? ""} onChange={(e) => { setReason(e.target.value); other(); }}>
            {box.reasons.map((r) => <option key={r.key} value={r.key}>{r.text}</option>)}
          </select>
        </div>
      )}
      <div className="message-row">
        <label className="message-label" htmlFor="message-subject">Subject</label>
        <input id="message-subject" type="text" maxLength={150} lang={lang} value={now.subject} onChange={(e) => change({ subject: e.target.value })} />
      </div>
      <div className="message-row message-row-tall">
        <span className="message-label" aria-hidden="true">Message</span>
        <textarea id="message-text" aria-label="The message" lang={lang} maxLength={5000} rows={Math.min(22, now.text.split("\n").length + 3)} value={now.text} onChange={(e) => change({ text: e.target.value })} />
      </div>
      {warns.length > 0 && <p className="warn" role="note">This may warn a dishonest customer: {warns.join(", ")}. You decide.</p>}
      {box.note && <p className="warn" role="note">{box.note}</p>}
      {note !== null && note !== box.note && <p className="error" role="alert">{note}</p>}
      {error && <ErrorNotice error={error} />}
      {asking && email !== null ? (
        <ConfirmBox title={`Send this to ${email}?`} yes="Yes, send it" onYes={send} onNo={() => setAsking(false)}>
          <p>It goes out once, in {nameOf(lang)}. The audit trail records that you told the customer.</p>
          {box.added_line && <p>This line is added at the end: “{box.added_line}”</p>}
        </ConfirmBox>
      ) : (
        <div className="actions">
          <button type="button" className="btn-main" disabled={email === null || Boolean(box.note) || !now.text.trim() || !now.subject.trim()} onClick={() => { setNote(null); setAsking(true); }}>Send</button>
          <button type="button" onClick={() => void navigator.clipboard?.writeText(now.text).then(() => setCopied(true), () => setCopied(false))}>Copy the text</button>
          <span role="status" className="muted">{copied ? "Copied" : "Nothing is sent before you say yes."}</span>
        </div>
      )}
    </div>
  );
}

function Address({ email, caseId, client, onSaved }: { email: string | null; caseId: string; client: MessageClient; onSaved: (saved: ContactView) => void }) {
  const [open, setOpen] = useState(email === null);
  const [value, setValue] = useState(email ?? "");
  const [wrong, setWrong] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  if (!open && email !== null) return <div className="message-row"><span className="message-label">To</span><p><strong>{email}</strong> <button type="button" className="linklike" onClick={() => { setValue(email); setOpen(true); }}>Change</button></p></div>;
  async function save() {
    const next = value.trim();
    if (!isEmail(next)) return setWrong(true);
    setBusy(true);
    setError(null);
    try {
      const saved = await client.setContact(caseId, next);
      setOpen(false);
      onSaved(saved);
    } catch (err: unknown) {
      setError(toApiError(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className={`message-row message-row-tall${wrong ? " field-invalid" : ""}`} noValidate onSubmit={(e) => { e.preventDefault(); void save(); }}>
      <label className="message-label" htmlFor="message-email">E-mail of the business</label>
      <div>
      <div className="message-address">
        <input id="message-email" type="email" autoComplete="off" maxLength={254} value={value} aria-invalid={wrong} aria-describedby="message-email-help" onChange={(e) => { setValue(e.target.value); setWrong(false); }} />
        <button type="submit" disabled={busy || value.trim() === ""}>Save</button>
      </div>
      <span id="message-email-help" className="field-help">We use it only to tell them the decision.</span>
      {wrong && <span className="field-error" role="alert">{WRONG_EMAIL}</span>}
      {error && <ErrorNotice error={error} />}
      </div>
    </form>
  );
}
