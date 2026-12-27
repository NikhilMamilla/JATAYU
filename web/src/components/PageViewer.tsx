// The View button and what it opens: a picture of one page of a document, drawn by the server (the file itself never
// comes to the browser). With an evidence id the server marks the bank row it names, when it finds it on the page.
import { useEffect, useRef, useState } from "react";

import type { PagePicture } from "../api/client";
import { type ApiError, toApiError } from "../errors";
import { Icon, Loader } from "../ui";
import { ErrorNotice } from "./common";

export interface PageClient {
  getDocumentPage(caseId: string, docId: string, page: number, evId?: string, signal?: AbortSignal): Promise<PagePicture>;
}

export interface Viewed {
  docId: string;
  title: string;
  /** Where the file came from, in words. */
  note?: string;
  page?: number;
  pages?: number | null;
  evId?: string;
}

type State = { kind: "loading" } | { kind: "none" } | { kind: "error"; error: ApiError } | { kind: "ready"; url: string; marked: boolean };

export function PageViewer({ client, caseId, doc, onClose }: { client: PageClient; caseId: string; doc: Viewed; onClose: () => void }) {
  const first = Math.max(1, doc.page ?? 1);
  const [page, setPage] = useState(first);
  const [state, setState] = useState<State>({ kind: "loading" });
  const closeRef = useRef<HTMLButtonElement>(null);
  const opener = useRef<Element | null>(null);

  useEffect(() => {
    opener.current = document.activeElement;
    closeRef.current?.focus();
    return () => {
      if (opener.current instanceof HTMLElement && opener.current.isConnected) opener.current.focus();
    };
  }, []);

  useEffect(() => {
    let active = true;
    const left = new AbortController();
    let url: string | null = null;
    setState({ kind: "loading" });
    client
      .getDocumentPage(caseId, doc.docId, page, page === first ? doc.evId : undefined, left.signal)
      .then((picture) => {
        if (!active) return;
        url = URL.createObjectURL(picture.blob);
        setState({ kind: "ready", url, marked: picture.marked });
      })
      .catch((err: unknown) => {
        if (!active) return;
        const error = toApiError(err);
        setState(error.code === "E-API-005" ? { kind: "none" } : { kind: "error", error });
      });
    return () => {
      active = false;
      left.abort();
      if (url !== null) URL.revokeObjectURL(url);
    };
  }, [client, caseId, doc, page, first]);

  // Before anything else on the page hears the key: Escape closes this window only.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.stopImmediatePropagation();
        onClose();
      }
      if (event.key === "ArrowLeft" || event.key === "ArrowRight") event.stopImmediatePropagation();
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [onClose]);

  const pages = doc.pages ?? null;
  return (
    <div className="viewer" role="dialog" aria-modal="true" aria-label={doc.title} onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className="viewer-box">
        <div className="viewer-head">
          <div>
            <h2>{doc.title}</h2>
            <p className="muted">
              {doc.note ? `${doc.note} ` : ""}
              {`Page ${page}${pages !== null ? ` of ${pages}` : ""}.`}
              {state.kind === "ready" && state.marked ? " The row behind this figure is marked." : ""}
            </p>
          </div>
          {pages !== null && pages > 1 && (
            <span className="viewer-pages">
              <button type="button" disabled={page <= 1} onClick={() => setPage(page - 1)}>
                Page before
              </button>
              <button type="button" disabled={page >= pages} onClick={() => setPage(page + 1)}>
                Next page
              </button>
            </span>
          )}
          <button type="button" ref={closeRef} onClick={onClose}>
            <Icon name="x" /> Close
          </button>
        </div>
        <div className="viewer-page" tabIndex={0} aria-label="The page">
          {state.kind === "loading" && <Loader size={96}>Opening the page…</Loader>}
          {state.kind === "none" && <p role="alert">There is no page to show for this document.</p>}
          {state.kind === "error" && <ErrorNotice error={state.error} />}
          {state.kind === "ready" && <img src={state.url} alt={`${doc.title}, page ${page}`} />}
        </div>
      </div>
    </div>
  );
}
