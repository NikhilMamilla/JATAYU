// Small shared components. All data text is rendered as React text nodes (escaped), never as HTML.
import { useEffect, useState } from "react";

import type { CaseStatus } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ApiError, friendlyMessage } from "../errors";

export function SyntheticBanner() {
  return (
    <div className="banner" role="note">
      SYNTHETIC DATA, DECISION SUPPORT ONLY. A human credit officer makes every decision.
    </div>
  );
}

export const SEEDED_DOCUMENTS_NOTE =
  "Demo path: the documents behind these cases are seeded synthetic test data, not uploaded files. What the " +
  "analysis reads from uploaded files is stated on the upload screen.";

/** Decision 63 (21 Dec): the demo runs on seeded documents and every screen that shows a case says so. Remove it only
 * when the worker reads documents that were uploaded through the screen. */
export function SeededDocumentsNote() {
  return (
    <div className="stub" role="note">
      {SEEDED_DOCUMENTS_NOTE}
    </div>
  );
}

const STATUS_LABELS: Record<CaseStatus, string> = {
  DRAFT: "Draft",
  UPLOADED: "Documents uploaded",
  QUEUED: "Queued for analysis",
  RUNNING: "Analysing",
  INTERRUPTED: "Interrupted",
  NEEDS_DOCS: "Needs documents",
  AGENT_FAILED: "Analysis failed",
  AWAITING_APPROVAL: "Awaiting approval",
  SENT_BACK: "Sent back",
  APPROVED: "Approved for sanction (draft)",
  REJECTED: "Rejected",
};

/** Status shown as words; the colour is extra, never the only signal. */
export function StatusChip({ status }: { status: CaseStatus }) {
  return <span className={`chip chip-${status.toLowerCase()}`}>{STATUS_LABELS[status]}</span>;
}

export function ErrorNotice({ error }: { error: ApiError }) {
  return (
    <div className="error" role="alert">
      <p>{friendlyMessage(error.code)}</p>
      <p className="muted">
        Code {error.code}
        {error.requestId ? ` · request ${error.requestId}` : ""}
      </p>
    </div>
  );
}

/** Footer line proving the UI reaches the API through the dev proxy. */
export function HealthFooter() {
  const { client } = useAuth();
  const [state, setState] = useState<"checking" | "ok" | string>("checking");
  useEffect(() => {
    let active = true;
    client
      .health()
      .then(() => active && setState("ok"))
      .catch((error: unknown) => active && setState(error instanceof ApiError ? error.code : "E-NET-002"));
    return () => {
      active = false;
    };
  }, [client]);
  const text =
    state === "checking" ? "checking…" : state === "ok" ? "reachable" : `unreachable (${state})`;
  return (
    <footer className="footer" aria-live="polite">
      API: {text}
    </footer>
  );
}

export function shortHash(hash: string): string {
  return `${hash.slice(0, 8)}…${hash.slice(-4)}`;
}
