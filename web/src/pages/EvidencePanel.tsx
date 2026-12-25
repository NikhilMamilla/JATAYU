// Evidence viewer (W3-RS-02): one evidence row read from GET /cases/{case_id}/evidence/{ev_id}, opened from an
// evidence chip. The server decides what belongs to the case: an unknown id and another case's id are the same 404.
// The excerpt is document text (untrusted): React renders it as a text node, never as HTML. Confidence is shown as a
// plain number, never compared with a cut-off (CCR-001 Addendum D.2).
// UI guide v2, page 18: it opens over the page from the right with every id it was given; the chosen one (the first,
// until the officer picks another) is read and shown below the list. Escape and Close both close it, and the focus goes
// back to the chip that opened it. It stays the only aside.card on the page.
// Readable sources: the whole list is read in one request (GET /cases/{case_id}/evidence?ids=, at most 50 a request).
// Each row says what it points at in words: a bank row "10 April 2025, Kavya Agencies, ₹2,50,000 out", another paper
// "KYC record, PAN". The id stays, small and grey, under the words. The party is document text: a text node only.
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";

import type { DocType, EvidenceBatch, EvidenceView } from "../api/types";
import { ErrorNotice } from "../components/common";
import { type PageClient, PageViewer, type Viewed } from "../components/PageViewer";
import { ApiError, toApiError } from "../errors";
import { DOCUMENT_KINDS } from "../lib/documents";
import { formatInr } from "../lib/formatInr";
import { Icon } from "../ui";

export interface EvidenceClient {
  getEvidence(caseId: string, evId: string): Promise<EvidenceView>;
  /** Up to MAX_EVIDENCE_BATCH ids of one case in one read. Without it the panel reads the chosen id alone. */
  getEvidenceList?(caseId: string, evIds: readonly string[]): Promise<EvidenceBatch>;
  getDocumentPage?: PageClient["getDocumentPage"];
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

export function EvidencePanel({
  client,
  caseId,
  evIds,
  onClose,
}: {
  client: EvidenceClient;
  caseId: string;
  evIds: readonly string[];
  onClose: () => void;
}) {
  const listKey = evIds.join("\n");
  const [pick, setPick] = useState<{ list: string; ev: string } | null>(null);
  // A new list starts again at its first id; a pick only counts for the list it was made in.
  const evId = pick !== null && pick.list === listKey && evIds.includes(pick.ev) ? pick.ev : (evIds[0] ?? "");
  const [single, setSingle] = useState<EvidenceState>({ kind: "loading" });
  const [list, setList] = useState<ListState>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  const listed = typeof client.getEvidenceList === "function";
  const [viewed, setViewed] = useState<Viewed | null>(null);
  const closeViewer = useCallback(() => setViewed(null), []);
  const panelRef = useRef<HTMLElement>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const openerRef = useRef<HTMLElement | null>(null);

  useLayoutEffect(() => {
    // Before the focus moves in: whatever had it outside the panel is the chip that opened it.
    const active = document.activeElement;
    if (active instanceof HTMLElement && !panelRef.current?.contains(active)) openerRef.current = active;
    headingRef.current?.focus();
  }, []);

  const close = useCallback(() => {
    const opener = openerRef.current;
    onClose();
    if (opener?.isConnected) opener.focus();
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

  return (
    <aside className="card evidence-panel" aria-label="Evidence viewer" ref={panelRef}>
      <div className="evidence-head">
        <h2 ref={headingRef} tabIndex={-1}>
          {evidenceNoun(evIds)}
        </h2>
        <button type="button" className="evidence-close" onClick={close}>
          <Icon name="x" />
          Close
        </button>
      </div>
      <ul className="evidence-ids">
        {evIds.map((ev) => {
          const view = readable(ev);
          const line = view ? sourceLine(view) : null;
          return (
            <li key={ev}>
              <button
                type="button"
                className={line ? "evidence evidence-readable" : "evidence"}
                aria-label={line ? `${line} (evidence ${ev})` : `Open evidence ${ev}`}
                aria-pressed={ev === evId}
                onClick={() => setPick({ list: listKey, ev })}
              >
                {line ? (
                  <>
                    <span className="evidence-line">{line}</span>
                    <span className="evidence-id">{ev}</span>
                  </>
                ) : (
                  ev
                )}
              </button>
            </li>
          );
        })}
      </ul>
      {state.kind === "ready" && client.getDocumentPage && (
        <p className="evidence-view">
          <button
            type="button"
            onClick={() =>
              setViewed({
                docId: state.evidence.doc_id,
                title: "The page it comes from",
                page: Math.max(1, state.evidence.page),
                evId: state.evidence.ev_id,
              })
            }
          >
            <Icon name="eye" /> View the page
          </button>
        </p>
      )}
      <EvidenceBody state={state} onRetry={() => setAttempt((n) => n + 1)} />
      {viewed && client.getDocumentPage && (
        <PageViewer client={client as PageClient} caseId={caseId} doc={viewed} onClose={closeViewer} />
      )}
    </aside>
  );
}

const NOT_FOUND = new ApiError("E-API-005", 404, false, null, {});

/** The chosen id's state from the one list read: an id the server left out is not part of this case. */
function fromList(list: ListState, evId: string): EvidenceState {
  if (list.kind !== "ready") return list;
  const evidence = list.byId.get(evId);
  return evidence ? { kind: "ready", evidence } : { kind: "error", error: NOT_FOUND };
}

function EvidenceBody({ state, onRetry }: { state: EvidenceState; onRetry: () => void }) {
  if (state.kind === "loading") return <p aria-live="polite">Loading evidence…</p>;
  if (state.kind === "error") {
    if (state.error.code === "E-API-005") {
      return (
        <div className="error" role="alert">
          <p>{NOT_IN_CASE}</p>
          <p className="muted">Code {state.error.code}</p>
        </div>
      );
    }
    return (
      <>
        <ErrorNotice error={state.error} />
        {state.error.retryable && (
          <button type="button" onClick={onRetry}>
            Try again
          </button>
        )}
      </>
    );
  }
  const { evidence } = state;
  const line = sourceLine(evidence);
  return (
    <>
      {line && <p className="evidence-says">{line}</p>}
      <dl className="facts">
        <dt>Document</dt>
        <dd>
          <code>{evidence.doc_id}</code>
        </dd>
        <dt>Where</dt>
        <dd>
          {pageText(evidence.page)} · {ordinalText(evidence.kind, evidence.row)}
        </dd>
        <dt>Kind</dt>
        <dd>{KIND_NAMES[evidence.kind]}</dd>
        <dt>Read by</dt>
        <dd>{sourceText(evidence.extraction_source)}</dd>
        <dt>Confidence</dt>
        <dd>{confidenceText(evidence.confidence_pct)}</dd>
        <dt>Recorded in run</dt>
        <dd>{evidence.created_run_no}</dd>
      </dl>
      <h3>Text on the document</h3>
      {evidence.text_excerpt === "" ? (
        <p className="muted">{NO_EXCERPT}</p>
      ) : (
        <pre className="excerpt">{evidence.text_excerpt}</pre>
      )}
      {evidence.synthetic && <p className="muted">Synthetic data.</p>}
      <p className="evidence-id">{evidence.ev_id}</p>
    </>
  );
}
