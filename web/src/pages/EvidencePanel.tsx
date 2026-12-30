// Evidence viewer (W3-RS-02): the proof behind a figure, read from GET /cases/{case_id}/evidence. The server decides what
// belongs to the case: an unknown id and another case's id are the same 404. The excerpt and the names are document text
// (untrusted): React renders them as text nodes, never as HTML. Confidence is a plain number, never compared with a
// cut-off (CCR-001 Addendum D.2).
// It takes the place of the page it was opened from (the page keeps its state, hidden). Back and Escape both close it,
// and the focus goes back to the chip that opened it.
// Money that went in a circle: one strip of the businesses with a button for each step, and under it the two rows of the
// chosen step, each on its own page. Anything else: one card, with the list of rows beside it when there are several.
// The whole list is read in one request (GET /cases/{case_id}/evidence?ids=, at most 50 a request). Ids, document ids
// and the run number are technical details, shown only on request.
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";

import type { DocType, EvidenceBatch, EvidenceView } from "../api/types";
import { PAGES_REFUSED, usePagePictures } from "../auth/pagePictures";
import { ErrorNotice } from "../components/common";
import { PageCut } from "../components/PageCut";
import type { PageClient } from "../components/PageViewer";
import { ApiError, toApiError } from "../errors";
import { DOCUMENT_KINDS } from "../lib/documents";
import { formatInr } from "../lib/formatInr";
import { titleName } from "../lib/names";
import { Icon, Loader } from "../ui";
import { backText, circleBoxes, daysText, type MoneyCircleData } from "./case/MoneyCircle";

export interface EvidenceClient {
  getEvidence(caseId: string, evId: string): Promise<EvidenceView>;
  /** Up to MAX_EVIDENCE_BATCH ids of one case in one read. Without it the panel reads the chosen id alone. */
  getEvidenceList?(caseId: string, evIds: readonly string[]): Promise<EvidenceBatch>;
  /** The page as a picture. Without it the stored text of the row is shown. */
  getDocumentPage?: PageClient["getDocumentPage"];
}

/** A finding as the API sends it: only a circle of money is drawn as steps. */
export interface CircleFinding {
  ev_ids: readonly string[];
  money_circle?: MoneyCircleData | null | undefined;
}

export type EvidenceState =
  | { kind: "loading" }
  | { kind: "error"; error: ApiError }
  | { kind: "ready"; evidence: EvidenceView };

export const KIND_NAMES: Readonly<Record<EvidenceView["kind"], string>> = {
  T: "Transaction",
  R: "Table row",
  F: "Field",
  P: "Page",
  S: "Scan signal",
};

const SOURCE_NAMES: Readonly<Record<string, string>> = {
  pdf_text: "PDF text layer",
  ocr: "OCR",
  table: "Table extraction",
  rule: "Rule",
  llm_suggestion: "Model suggestion",
};

export const NOT_IN_CASE = "This evidence id is not part of this case.";
export const MAX_EVIDENCE_BATCH = 50;

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

/** "2025-04-10" -> "10 April 2025", read from the digits (no time zone can move the day). */
export function longDate(iso: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  const month = match ? MONTHS[Number(match[2]) - 1] : undefined;
  return match && month ? `${Number(match[3])} ${month} ${match[1]}` : iso;
}

/** Whole rupees without ".00" ("₹2,50,000"); paise stay when there are any. Integer paise only, no float. */
export function rupees(paise: number): string {
  return formatInr(paise).replace(/\.00$/, "");
}

const PAPER_NAMES: Readonly<Partial<Record<DocType, string>>> = Object.fromEntries(DOCUMENT_KINDS.map((k) => [k.type, k.name]));

const FIELD_NAMES: Readonly<Record<string, string>> = {
  pan: "PAN",
  gstin: "GSTIN",
  gstin_hash: "GSTIN",
  name: "Name",
  legal_name: "Legal name",
  entity_name: "Business name",
  applicant_name: "Applicant name",
  holder_name: "Account holder",
  bank_name: "Bank",
  account_no_masked: "Account number",
  date_of_birth_or_incorporation: "Date of birth or incorporation",
  date_of_incorporation: "Date of incorporation",
  date_of_commencement: "Date business began",
  registration_number: "Udyam number",
  enterprise_class: "Enterprise class",
  nic_code: "NIC code",
  related_persons: "Related person",
  bureau_score: "Bureau score",
  report_date: "Report date",
  requested_amount_paise: "Amount asked for",
  tenure_months: "Tenure",
  dpd30_12m_count: "Payments 30+ days late, last 12 months",
  dpd90_24m_count: "Payments 90+ days late, last 24 months",
  enquiries_6m_count: "Credit enquiries, last 6 months",
  utilisation_bp: "Credit used",
  account_count: "Loan accounts",
  report_kind: "Report type",
  history_months: "Credit history",
  audited: "Audited",
  months_in_period: "Months covered",
  revenue_from_operations_paise: "Sales",
  profit_after_tax_paise: "Profit after tax",
  current_maturities_ltd_paise: "Long-term debt due this year",
  total_borrowings_paise: "Total borrowings",
  taxable_outward_paise: "Taxable sales",
  cgst_paise: "CGST",
  sgst_paise: "SGST",
  igst_paise: "IGST",
  cess_paise: "Cess",
  filing_frequency: "Filing frequency",
  filing_status: "Filing status",
  filed_on: "Filed on",
  assessment_year: "Assessment year",
  gross_receipts_paise: "Gross receipts",
  presumptive_scheme: "Presumptive scheme",
  purpose: "Purpose",
  applicant_identifiers: "Applicant identifiers",
  period_start: "Statement start",
  period_end: "Statement end",
  opening_balance_paise: "Opening balance",
  closing_balance_paise: "Closing balance",
};

/** A parsed field name in words: "pan" -> "PAN", "net_profit_paise" -> "Net profit". */
export function fieldText(field: string): string {
  const known = FIELD_NAMES[field];
  if (known) return known;
  const words = field.replace(/_(paise|bp)$/, "").replace(/_/g, " ").trim();
  return words === "" ? field : words.charAt(0).toUpperCase() + words.slice(1);
}

/** What the id points at, in words; null when the server sent nothing more than where it is. */
export function sourceLine(view: EvidenceView): string | null {
  const { txn_date: day, amount_paise: amount, direction } = view;
  if (view.kind === "T" && day && amount !== null && amount !== undefined && direction) {
    const parts = [longDate(day)];
    if (view.party) parts.push(view.party);
    parts.push(`${rupees(amount)} ${direction === "DR" ? "out" : "in"}`);
    return parts.join(", ");
  }
  const paper = view.doc_type ? PAPER_NAMES[view.doc_type] : undefined;
  if (!paper) return null;
  return view.field_name ? `${paper}, ${fieldText(view.field_name)}` : `${paper}, ${pageText(view.page).toLowerCase()}`;
}

type ListState =
  | { kind: "loading" }
  | { kind: "error"; error: ApiError }
  | { kind: "ready"; byId: ReadonlyMap<string, EvidenceView> };

function chunks(ids: readonly string[]): string[][] {
  const out: string[][] = [];
  for (let i = 0; i < ids.length; i += MAX_EVIDENCE_BATCH) out.push(ids.slice(i, i + MAX_EVIDENCE_BATCH));
  return out;
}
export const NO_EXCERPT = "No text excerpt is stored for this evidence.";

/** Page 0 means the evidence is about the whole document (for example a scan signal). */
export function pageText(page: number): string {
  return page === 0 ? "Whole document" : `Page ${page}`;
}

/** The row number means a field line for F, a table row for T and R, and an item for P and S. */
export function ordinalText(kind: EvidenceView["kind"], row: number): string {
  if (kind === "F") return `Field line ${row}`;
  if (kind === "T" || kind === "R") return `Row ${row}`;
  return row === 0 ? "None" : `Item ${row}`;
}

export function sourceText(source: string): string {
  return SOURCE_NAMES[source] ?? source;
}

export function confidenceText(pct: number | null | undefined): string {
  return pct === null || pct === undefined ? "Not recorded" : `${pct}%`;
}

/** "transaction" when every id is a transaction row (ev:<hash>:T:...), otherwise "source". */
export function evidenceWord(evIds: readonly string[]): string {
  return evIds.length > 0 && evIds.every((ev) => ev.split(":")[2] === "T") ? "transaction" : "source";
}

/** "6 transactions", "1 source": the panel's heading. */
export function evidenceNoun(evIds: readonly string[]): string {
  return `${evIds.length} ${evidenceWord(evIds)}${evIds.length === 1 ? "" : "s"}`;
}

const READ_FROM: Readonly<Record<string, string>> = {
  pdf_text: "Read from the PDF text",
  ocr: "Read by OCR",
  table: "Read from the table on the page",
};

const NUMBERS = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten"];
const count = (n: number, noun: string) => `${NUMBERS[n] ?? n} ${noun}${n === 1 ? "" : "s"}`;
const nameKey = (name: string) => name.toUpperCase().replace(/[^A-Z0-9]/g, "");
/** The same business: one name may carry more words than the other ("Zorvex Textiles", "Zorvex Textiles Private Limited"). */
function sameName(a: string, b: string): boolean {
  const [x, y] = [nameKey(a), nameKey(b)];
  return x !== "" && y !== "" && (x.startsWith(y) || y.startsWith(x));
}

export interface CircleStep {
  from: string;
  to: string;
  out: EvidenceView[];
  in: EvidenceView[];
}

/** The rows of each step of the circle, in its order: what left the first business and what arrived at the next. */
export function circleSteps(parties: readonly string[], views: readonly EvidenceView[], holders: ReadonlyMap<string, string>): CircleStep[] {
  const pick = (way: "DR" | "CR", holder: string, other: string) =>
    views
      .filter((v) => {
        const owner = holders.get(v.doc_id);
        return v.kind === "T" && v.direction === way && !!v.party && sameName(v.party, other) && (!owner || sameName(owner, holder));
      })
      .sort((a, b) => (a.txn_date ?? "").localeCompare(b.txn_date ?? ""));
  return parties.map((from, i) => {
    const to = parties[(i + 1) % parties.length] ?? from;
    return { from, to, out: pick("DR", from, to), in: pick("CR", to, from) };
  });
}

export function EvidencePanel({
  client,
  caseId,
  evIds,
  onClose,
  backTo = "Back",
  findings = [],
  holders = NO_HOLDERS,
}: {
  client: EvidenceClient;
  caseId: string;
  evIds: readonly string[];
  onClose: () => void;
  /** What Back goes back to: the name of the business. */
  backTo?: string;
  /** The findings of the case: the one these ids belong to says whether they are a circle. */
  findings?: readonly CircleFinding[];
  /** Whose bank statement a document is, by document id. */
  holders?: ReadonlyMap<string, string>;
}) {
  const listKey = evIds.join("\n");
  const [pick, setPick] = useState<{ list: string; ev: string } | null>(null);
  // A new list starts again at its first id; a pick only counts for the list it was made in.
  const evId = pick !== null && pick.list === listKey && evIds.includes(pick.ev) ? pick.ev : (evIds[0] ?? "");
  const [single, setSingle] = useState<EvidenceState>({ kind: "loading" });
  const [list, setList] = useState<ListState>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [tech, setTech] = useState(false);
  const [step, setStep] = useState(0);
  const listed = typeof client.getEvidenceList === "function";
  const panelRef = useRef<HTMLElement>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const openerRef = useRef<{ chip: HTMLElement; scroll: number } | null>(null);

  useLayoutEffect(() => {
    // Before the focus moves in: whatever had it outside the panel is the chip that opened it.
    const active = document.activeElement;
    const page = document.documentElement;
    if (active instanceof HTMLElement && !panelRef.current?.contains(active)) openerRef.current = { chip: active, scroll: page.scrollTop };
    page.scrollTop = 0;
    headingRef.current?.focus({ preventScroll: true });
  }, []);

  const close = useCallback(() => {
    const opener = openerRef.current;
    flushSync(onClose); // the page is back before its chip can take the focus
    if (!opener?.chip.isConnected) return;
    document.documentElement.scrollTop = opener.scroll;
    opener.chip.focus({ preventScroll: true });
  }, [onClose]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") close();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [close]);

  useEffect(() => {
    const readList = client.getEvidenceList;
    if (!readList) return;
    let active = true; // a late answer for an earlier list never replaces the current one
    setList({ kind: "loading" });
    Promise.all(chunks(listKey === "" ? [] : listKey.split("\n")).map((ids) => readList.call(client, caseId, ids)))
      .then((batches) => {
        if (!active) return;
        const byId = new Map<string, EvidenceView>();
        for (const batch of batches) for (const item of batch.items) byId.set(item.ev_id, item);
        setList({ kind: "ready", byId });
      })
      .catch((err: unknown) => active && setList({ kind: "error", error: toApiError(err) }));
    return () => {
      active = false;
    };
  }, [client, caseId, listKey, attempt]);

  useEffect(() => {
    if (listed) return;
    let active = true; // a late answer for an earlier chip never replaces the current one
    setSingle({ kind: "loading" });
    client
      .getEvidence(caseId, evId)
      .then((evidence) => active && setSingle({ kind: "ready", evidence }))
      .catch((err: unknown) => active && setSingle({ kind: "error", error: toApiError(err) }));
    return () => {
      active = false;
    };
  }, [listed, client, caseId, evId, attempt]);

  const state: EvidenceState = listed ? fromList(list, evId) : single;
  const readable = (ev: string) => (list.kind === "ready" ? list.byId.get(ev) : undefined);

  // A circle is drawn only when these ids are its rows and its steps can be told apart; otherwise the rows are a list.
  const circle = evIds.length > 1 ? findings.find((f) => f.money_circle && evIds.every((ev) => f.ev_ids.includes(ev)))?.money_circle : undefined;
  const boxes = circle ? circleBoxes(circle.parties) : null;
  const views = list.kind === "ready" ? evIds.flatMap((ev) => list.byId.get(ev) ?? []) : [];
  const steps = boxes ? circleSteps(boxes.map((b) => b.label), views, holders) : [];
  const isCircle = circle !== undefined && circle !== null && boxes !== null && steps.every((s) => s.out.length + s.in.length > 0);

  const only = evIds.length === 1 && state.kind === "ready" ? state.evidence : null;
  const title = isCircle ? "Money that went in a circle" : only?.field_name ? fieldText(only.field_name) : evidenceNoun(evIds);
  const card = (view: EvidenceView, badge?: string) => (
    <ProofCard key={view.ev_id} client={client} caseId={caseId} view={view} holder={holders.get(view.doc_id)} badge={badge} tech={tech} />
  );
  const chosen = steps[step] ?? steps[0];

  return (
    <section className="proof" aria-label="Evidence viewer" ref={panelRef}>
      <div className="proof-bar">
        <p className="back">
          <button type="button" onClick={close}>
            <Icon name="arrow-left" /> <span>{backTo}</span>
          </button>
        </p>
        <h1 ref={headingRef} tabIndex={-1}>{title}</h1>
        <button type="button" className="proof-tech-button" aria-pressed={tech} onClick={() => setTech(!tech)}>
          {tech ? "Hide technical details" : "Show technical details"}
        </button>
      </div>
      {isCircle && circle && boxes && chosen ? (
        <>
          <p className="proof-lead">
            {circleLead(circle, boxes[0]?.name === "The applicant" ? "the business" : titleName(boxes[0]?.label ?? ""))}{" "}
            {count(views.length, "row")} in {count(new Set(views.map((v) => v.doc_id)).size, "bank statement").toLowerCase()} {views.length === 1 ? "proves" : "prove"} it. Choose a step to see its rows.
          </p>
          <div className="proof-circle">
            {boxes.map((box, i) => (
              <PartyAndStep key={i} name={titleName(box.label)} applicant={box.name === "The applicant"} n={i + 1} step={steps[i]!} on={steps[i] === chosen} onChoose={() => setStep(i)} />
            ))}
            <div className="proof-party proof-party-back">
              <small>Back to the start</small>
              <b>{titleName(boxes[0]?.label ?? "")}</b>
            </div>
          </div>
          <div className="proof-cards">
            {(["out", "in"] as const).map((way, i) => {
              const badge = way === "out" ? "1. Money left" : "2. Money arrived";
              return chosen[way].length > 0 ? (
                chosen[way].map((view) => card(view, badge))
              ) : (
                <p key={i} className="proof-card proof-text">
                  <strong>{badge}.</strong> The proof has no bank row of {titleName(way === "out" ? chosen.from : chosen.to)} for this step.
                </p>
              );
            })}
          </div>
        </>
      ) : (
        <>
          <p className="proof-lead">{evIds.length > 1 ? "Choose a row to see it on the page it was read from." : "This is the page it was read from."}</p>
          <div className={evIds.length > 1 ? "proof-list" : undefined}>
            {evIds.length > 1 && (
              <ul className="evidence-ids">
                {evIds.map((ev, i) => {
                  const view = readable(ev);
                  const line = view ? sourceLine(view) : null;
                  const plain = listed ? `Source ${i + 1}` : ev;
                  return (
                    <li key={ev}>
                      <button type="button" className="evidence" aria-label={line ?? `Open evidence ${listed ? i + 1 : ev}`} aria-pressed={ev === evId} onClick={() => setPick({ list: listKey, ev })}>
                        <span className="evidence-line">{line ?? plain}</span>
                        {tech && listed && <span className="evidence-id">{ev}</span>}
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
            <div className="proof-cards">
              {state.kind === "ready" ? card(state.evidence) : <NotReady state={state} onRetry={() => setAttempt((n) => n + 1)} />}
            </div>
          </div>
        </>
      )}
      {(listed ? views.some((v) => v.synthetic) : state.kind === "ready" && state.evidence.synthetic) && <p className="proof-note">Synthetic data.</p>}
    </section>
  );
}

/** Whose bank statement each document is, from the case's own list of documents. */
export function holdersOf(documents: readonly { doc_id: string; holder_label?: string | null }[] | undefined): ReadonlyMap<string, string> {
  return new Map((documents ?? []).flatMap((d) => (d.holder_label ? [[d.doc_id, d.holder_label] as const] : [])));
}

const NO_HOLDERS: ReadonlyMap<string, string> = new Map();
const NOT_FOUND = new ApiError("E-API-005", 404, false, null, {});

function circleLead(circle: MoneyCircleData, home: string): string {
  const amount = rupees(Number(circle.amount_paise));
  if (circle.trips === 1) return `${amount} left ${home} and came back to it in ${daysText(circle.elapsed_days)}.`;
  return `${backText(amount, circle.elapsed_days, circle.trips, home)}.`;
}

/** "2025-05-11" -> "11 May". */
const shortDate = (iso: string | null | undefined) => (iso ? longDate(iso).split(" ").slice(0, 2).map((w) => w.slice(0, 3)).join(" ") : "");

function PartyAndStep({ name, applicant, n, step, on, onChoose }: { name: string; applicant: boolean; n: number; step: CircleStep; on: boolean; onChoose: () => void }) {
  const rows = step.out.length > 0 ? step.out : step.in;
  const when = rows.length === 1 ? shortDate(rows[0]?.txn_date) : `${rows.length} payments`;
  return (
    <>
      <div className="proof-party">
        <small>{applicant ? "The business asking" : "Another business"}</small>
        <b>{name}</b>
      </div>
      <button type="button" className="proof-arrow" aria-pressed={on} onClick={onChoose}>
        <small>Step {n} · {when}</small>
        <b>{rupees(rows.reduce((sum, r) => sum + (r.amount_paise ?? 0), 0))}</b>
        <i aria-hidden="true" />
      </button>
    </>
  );
}

/** The chosen id's state from the one list read: an id the server left out is not part of this case. */
function fromList(list: ListState, evId: string): EvidenceState {
  if (list.kind !== "ready") return list;
  const evidence = list.byId.get(evId);
  return evidence ? { kind: "ready", evidence } : { kind: "error", error: NOT_FOUND };
}

function NotReady({ state, onRetry }: { state: Exclude<EvidenceState, { kind: "ready" }>; onRetry: () => void }) {
  if (state.kind === "loading") return <Loader>Loading evidence…</Loader>;
  if (state.error.code === "E-API-005") {
    return (
      <div className="error" role="alert">
        <p>{NOT_IN_CASE}</p>
        <p className="muted">Code {state.error.code}</p>
      </div>
    );
  }
  return (
    <div>
      <ErrorNotice error={state.error} />
      {state.error.retryable && (
        <button type="button" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}

/** One source: what it is, where it was read, and its page cut to the row. */
function ProofCard({ client, caseId, view, holder, badge, tech }: { client: EvidenceClient; caseId: string; view: EvidenceView; holder: string | undefined; badge: string | undefined; tech: boolean }) {
  const [whole, setWhole] = useState(false);
  const [cut, setCut] = useState(false);
  const allowed = usePagePictures(); // an analyst gets the text only: a picture shows the full PAN
  const pictures = allowed && client.getDocumentPage !== undefined;
  const money = view.kind === "T" && view.txn_date && view.direction && view.amount_paise !== null && view.amount_paise !== undefined;
  const paper = (view.doc_type && PAPER_NAMES[view.doc_type]) || "Document";
  const title = holder && view.doc_type === "BANK_STATEMENT" ? `${titleName(holder)}’s statement` : paper;
  const out = view.direction === "DR";
  const where = `${pageText(view.page)}, ${ordinalText(view.kind, view.row).toLowerCase()}`;
  const text = view.text_excerpt === "" ? <p className="muted">{NO_EXCERPT}</p> : <pre className="excerpt">{view.text_excerpt}</pre>;
  return (
    <section className="proof-card" aria-label={title}>
      <header>
        <span className={money ? `proof-badge proof-badge-${out ? "out" : "in"}` : "proof-badge"}>{badge ?? (money ? (out ? "Money left" : "Money arrived") : "Source")}</span>
        <h2>{title}</h2>
        <p>
          {money && (
            <>
              <b>{rupees(view.amount_paise ?? 0)} {out ? "out" : "in"}</b>
              {!badge && view.party ? ` ${out ? "to" : "from"} ${titleName(view.party)}` : ""} on {longDate(view.txn_date ?? "")} ·{" "}
            </>
          )}
          {view.field_name ? `${fieldText(view.field_name)} · ` : ""}{where} · {READ_FROM[view.extraction_source] ?? `Read by: ${sourceText(view.extraction_source)}`}
        </p>
        {cut && <button type="button" onClick={() => setWhole(!whole)}>{whole ? "Show only the row" : "Show the whole page"}</button>}
      </header>
      {pictures ? (
        <PageCut client={client as PageClient} caseId={caseId} docId={view.doc_id} page={Math.max(1, view.page)} evId={view.ev_id} title={title} whole={whole} onCut={setCut} />
      ) : (
        <div className="proof-text">
          {text}
          {!allowed && <p className="muted">{PAGES_REFUSED}</p>}
        </div>
      )}
      {tech && (
        <div className="proof-tech">
          <p>
            Evidence id <span className="evidence-id">{view.ev_id}</span> · Document <code>{view.doc_id}</code> · Kind: {KIND_NAMES[view.kind]} · Read by: {sourceText(view.extraction_source)} · Confidence:{" "}
            {confidenceText(view.confidence_pct)} · Recorded in run {view.created_run_no}
          </p>
          {pictures && (
            <>
              <h3>Text on the document</h3>
              {text}
            </>
          )}
        </div>
      )}
    </section>
  );
}
