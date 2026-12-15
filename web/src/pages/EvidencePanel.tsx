// Evidence viewer (W3-RS-02): one evidence row read from GET /cases/{case_id}/evidence/{ev_id}, opened from an
// evidence chip. The server decides what belongs to the case: an unknown id and another case's id are the same 404.
// The excerpt is document text (untrusted): React renders it as a text node, never as HTML. Confidence is shown as a
// plain number, never compared with a cut-off (CCR-001 Addendum D.2).
import { useEffect, useState } from "react";

import type { EvidenceView } from "../api/types";
import { ErrorNotice } from "../components/common";
import { type ApiError, toApiError } from "../errors";

export interface EvidenceClient {
  getEvidence(caseId: string, evId: string): Promise<EvidenceView>;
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

export function EvidencePanel({
  client,
  caseId,
  evId,
  onClose,
}: {
  client: EvidenceClient;
  caseId: string;
  evId: string;
  onClose: () => void;
}) {
  const [state, setState] = useState<EvidenceState>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);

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
    <aside className="card" aria-label="Evidence viewer">
      <h2>
        Evidence <code>{evId}</code>
      </h2>
      <EvidenceBody state={state} onRetry={() => setAttempt((n) => n + 1)} />
      <button type="button" onClick={onClose}>
        Close
      </button>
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
