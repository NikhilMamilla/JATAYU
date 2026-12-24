// Evidence viewer (W3-RS-02): one evidence row read from GET /cases/{case_id}/evidence/{ev_id}, opened from an
// evidence chip. The server decides what belongs to the case: an unknown id and another case's id are the same 404.
// The excerpt is document text (untrusted): React renders it as a text node, never as HTML. Confidence is shown as a
// plain number, never compared with a cut-off (CCR-001 Addendum D.2).
// UI guide v2, page 18: it opens over the page from the right with every id it was given; the chosen one (the first,
// until the officer picks another) is read and shown below the list. Escape and Close both close it, and the focus goes
// back to the chip that opened it. It stays the only aside.card on the page.
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";

import type { EvidenceView } from "../api/types";
import { ErrorNotice } from "../components/common";
import { type PageClient, PageViewer, type Viewed } from "../components/PageViewer";
import { type ApiError, toApiError } from "../errors";
import { Icon } from "../ui";

export interface EvidenceClient {
  getEvidence(caseId: string, evId: string): Promise<EvidenceView>;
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
  const [state, setState] = useState<EvidenceState>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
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
    let active = true; // a late answer for an earlier chip never replaces the current one
    setState({ kind: "loading" });
    client
      .getEvidence(caseId, evId)
      .then((evidence) => active && setState({ kind: "ready", evidence }))
      .catch((err: unknown) => active && setState({ kind: "error", error: toApiError(err) }));
    return () => {
      active = false;
    };
  }, [client, caseId, evId, attempt]);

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
        {evIds.map((ev) => (
          <li key={ev}>
            <button
              type="button"
              className="evidence"
              aria-label={`Open evidence ${ev}`}
              aria-pressed={ev === evId}
              onClick={() => setPick({ list: listKey, ev })}
            >
              {ev}
            </button>
          </li>
        ))}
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
  return (
    <>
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
    </>
  );
}
