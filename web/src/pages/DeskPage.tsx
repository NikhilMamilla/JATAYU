// The first page after sign in: what waits for the officer, what the agents found, and how well the checks did when we
// tested them. Every number is a count of stored results (GET /engine/desk).
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import type { ApiClient } from "../api/client";
import type { DeskView } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ErrorNotice } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { documentName } from "../lib/documents";
import { ruleWords } from "../lib/words";
import { Chip, Icon, Loader } from "../ui";
import { rupeesText } from "./case/MoneyCircle";
import { AGENT_INFO } from "./engine/agents";

const FOUND: Record<string, string> = {
  CIRCULAR_TRADING: "Money went in a circle",
  ROUND_TRIPPING: "Money went out and came back",
  WINDOW_DRESSING: "Account filled at month end",
  GST_BANK_MISMATCH: "Bank and GST don't match",
  KYC_IDENTITY_MISMATCH: "A paper of another company",
  UDYAM_INVALID: "Udyam certificate doesn't match",
  BALANCE_BREAK: "A balance in a statement does not add up",
  HIDDEN_TEXT: "Hidden text in a file",
  INJECTION_PHRASE: "A sentence that gives orders",
  ACTIVE_CONTENT: "A script inside a file",
  TAMPER_METADATA: "Signs that a file was changed",
  EXTRACTION_FAILED: "A part of a file was not used",
  DOC_MISSING: "A paper is missing",
  PAGE_SEQUENCE: "Pages are missing",
  FS_MISMATCH: "Financial statements don't match",
  NO_FEASIBLE_STRUCTURE: "No loan fits every limit",
};
const TRICK: Record<string, string> = {
  circle: "Money round in a circle", bounce: "Paid out and back", sales: "Smaller number to GST", swap: "Another company's paper",
  edit: "Changed number in a statement", hide: "Hidden sentence", none: "Honest business left alone",
};

/** 12,50,000 rupees as "₹12.5 lakh": the page is read from a distance; the case page has the exact amount. */
export function shortMoney(paise: number): string {
  const lakh = paise / 1_00_000_00;
  if (lakh >= 100) return `₹${(lakh / 100).toFixed(2).replace(/\.?0+$/, "")} crore`;
  if (lakh >= 1) return `₹${lakh.toFixed(1).replace(/\.0$/, "")} lakh`;
  return rupeesText(paise);
}

type Line = DeskView["waiting"][number];
type Choice = "ALL" | Line["group"];
/** The order of the list and of the buttons above it. */
const PICKS: [Choice, string][] = [["ALL", "All"], ["STUCK", "Stuck"], ["READY", "Ready"], ["ANSWERS", "Answer first"], ["BLOCKED", "Blocked"]];
const PER_PAGE = 3;
const CHIP: Record<Line["group"], [tone: "pass" | "warn" | "solid", text: string]> = {
  STUCK: ["warn", "Stuck"], READY: ["pass", "Ready"], ANSWERS: ["warn", "Answer first"], BLOCKED: ["solid", "Blocked"],
};

function why({ why: code, missing = [] }: Line): string {
  if (code === "MISSING") return missing.length > 2 ? `${missing.length} papers are missing` : `Missing: ${missing.map(documentName).join(", ")}`;
  if (code === "STOPPED") return "The analysis stopped. Start it again";
  if (code === "NOT_STARTED") return "All papers are here. Start the analysis";
  if (code === "ANSWERED") return "No objection blocks it any more";
  if (code === "NO_LOAN") return "The agents could not propose a loan";
  if (code === "CIRCLE") return "Money went in a circle";
  if (code === "CLEAR") return "Every rule passed, no objection";
  if (code === "STATEMENT") return "A row of the bank statement does not add up";
  if (code === "OBJECTIONS") return "Objections need an answer";
  return `Did not pass: ${ruleWords(code)}`;
}

function Bars({ rows, of }: { rows: [string, number][]; of: number }) {
  return (
    <ul className="desk-bars">
      {rows.map(([name, n]) => (
        <li key={name}><span>{name}</span><progress max={of} value={n} aria-label={name} /><strong>{n}</strong></li>
      ))}
    </ul>
  );
}

/** Three cases at a time. The chosen button and page survive the refresh; a page that is gone shows the last one.
 * `total`: how many wait in all. The server sends the most urgent 200, and the page says so when there are more. */
function Waiting({ lines, total, title }: { lines: Line[]; total: number; title: string }) {
  const [pick, setPick] = useState<Choice>("ALL");
  const [wanted, setPage] = useState(0);
  const of = (p: Choice) => (p === "ALL" ? PICKS.flatMap(([group]) => lines.filter((c) => c.group === group)) : lines.filter((c) => c.group === p));
  const chosen = of(pick);
  const pages = Math.max(1, Math.ceil(chosen.length / PER_PAGE));
  const page = Math.min(wanted, pages - 1);
  const first = page * PER_PAGE;
  const shown = chosen.slice(first, first + PER_PAGE);
  return (
    <section className="box desk-wait" aria-labelledby="desk-wait-title">
      <div className="card-head">
        <h2 id="desk-wait-title">{title}</h2>
        <div className="picks" role="group" aria-label="Show which cases">
          {PICKS.filter(([p]) => p !== "ANSWERS" || pick === p || of(p).length > 0).map(([p, word]) => (
            <button key={p} type="button" className="pick" aria-pressed={pick === p} onClick={() => { setPick(p); setPage(0); }}>{word} {of(p).length}</button>
          ))}
        </div>
      </div>
      <ul className="desk-rows">
        {shown.map((c) => (
          <li key={c.case_id}>
            <Link to={`/cases/${encodeURIComponent(c.case_id)}`}>
              <span className="desk-name" title={c.name}>{c.name}</span>
              <span className="desk-why">{why(c)} · {c.waited}</span>
              <span className="desk-amount">{c.amount_paise ? shortMoney(c.amount_paise) : ""}</span>
              <Chip tone={CHIP[c.group][0]}>{CHIP[c.group][1]}</Chip>
              <Icon name="chevron-right" />
            </Link>
          </li>
        ))}
        {shown.length === 0 && <li className="muted desk-none">{lines.length === 0 ? "Every finished case has a decision." : "No case of this kind waits."}</li>}
      </ul>
      <div className="pager">
        <span aria-live="polite">{shown.length === 0 ? "No cases here" : `Showing ${first + 1}–${first + shown.length} of ${chosen.length}`}</span>
        <span className="pager-arrows">
          <button type="button" className="round" aria-label="Previous cases" disabled={page === 0} onClick={() => setPage(page - 1)}><Icon name="chevron-left" /></button>
          <span>{page + 1} of {pages}</span>
          <button type="button" className="round" aria-label="Next cases" disabled={page === pages - 1} onClick={() => setPage(page + 1)}><Icon name="chevron-right" /></button>
        </span>
      </div>
      {total > lines.length && <p className="muted desk-foot">The {lines.length} most urgent of {total} waiting cases are listed. Every case is on the Cases page.</p>}
    </section>
  );
}

export function DeskPage() {
  const { client, session } = useAuth();
  return <Desk client={client} reads={session?.user.role === "analyst"} />;
}

/** `reads`: this user decides nothing, so nothing on the page asks for it. */
export function Desk({ client, reads = false }: { client: Pick<ApiClient, "getDesk">; reads?: boolean }) {
  const [desk, setDesk] = useState<DeskView | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  useEffect(() => {
    let active = true;
    const load = () => client.getDesk().then((d) => active && setDesk(d)).catch((e: unknown) => active && setError(toApiError(e)));
    void load();
    const timer = window.setInterval(() => void load(), 5000);
    return () => { active = false; window.clearInterval(timer); };
  }, [client]);
  if (error && !desk) return <ErrorNotice error={error} />;
  if (!desk) return <Loader kind="page">Loading the desk…</Loader>;
  const measured = desk.measured;
  const tricks = (measured?.tricks ?? []).filter((t) => t.trick !== "none");
  const honest = measured?.tricks.find((t) => t.trick === "none");
  const sum = (key: "tried" | "right") => tricks.reduce((n, t) => n + t[key], 0);
  return (
    <section className="desk" aria-labelledby="desk-title">
      <div className="page-head">
        <h1 id="desk-title">{desk.waiting_total === 0 ? `Nothing waits for ${reads ? "a decision" : "you"}` : `${desk.waiting_total} ${desk.waiting_total === 1 ? "case waits" : "cases wait"} for ${reads ? "an officer" : "you"}`}</h1>
        {!reads && <Link className="btn btn-main" to="/cases/new"><Icon name="plus" /> New case</Link>}
      </div>
      <dl className="stats">
        <div><dt>Asked for in all cases</dt><dd>{shortMoney(desk.asked_paise)}</dd></div>
        <div className="stat-stop"><dt>Stopped, nobody can approve it</dt><dd>{shortMoney(desk.blocked_paise)}</dd></div>
        <div><dt>Decided by a person</dt><dd>{desk.decided} of {desk.cases}</dd></div>
      </dl>
      <div className="desk-grid">
        <Waiting lines={desk.waiting} total={desk.waiting_total} title={reads ? "Waiting for a decision" : "Your decision"} />
        <div className="desk-side">
          <section className="box">
            <h2 className="box-title">What the agents found</h2>
            {desk.found.length === 0 ? <p className="muted">Nothing serious so far.</p> : <Bars of={desk.cases} rows={desk.found.slice(0, 6).map((f) => [FOUND[f.code] ?? f.code.toLowerCase().replaceAll("_", " "), f.cases])} />}
            {desk.agents.length > 0 && <p className="muted desk-foot">Raised by {desk.agents.map((a) => AGENT_INFO.find((x) => x.id === a.code)?.name ?? a.code).join(", ")}.</p>}
          </section>
          {measured && (
            <section className="box">
              <h2 className="box-title">How well does it catch?</h2>
              <p className="desk-score"><strong>{sum("right")} of {sum("tried")}</strong> planted tricks caught</p>
              {honest && <p className="desk-score"><strong>{honest.right} of {honest.tried}</strong> honest businesses left alone</p>}
              <details className="why"><summary>Each trick, and what this does not prove</summary>
                <ul className="desk-tricks">{measured.tricks.map((t) => <li key={t.trick}><span>{TRICK[t.trick] ?? t.trick}</span><span>{t.right} of {t.tried}</span></li>)}</ul>
                <p>{measured.note} Measured on {measured.measured_on}.</p>
              </details>
              {!reads && <Link to="/try">Try to fool it yourself</Link>}
            </section>
          )}
        </div>
      </div>
    </section>
  );
}
