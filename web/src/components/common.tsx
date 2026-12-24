// Small shared components. All data text is rendered as React text nodes (escaped), never as HTML.
import { useEffect, useState } from "react";

import type { CaseStatus } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ApiError, friendlyMessage } from "../errors";
import { Icon, type IconName, Message } from "../ui";

export const SEEDED_DOCUMENTS_NOTE =
  "The demo businesses and their documents are made up by us. Every case is read from its PDF files, and a person makes every decision.";

/** Decision 63 (21 Dec), changed by decision 95: the demo cases go through the real upload now, so nothing is loaded as
 * data. The note still says that the businesses are made up. */
export function SeededDocumentsNote() {
  return (
    <div className="slimnote" role="note">
      {SEEDED_DOCUMENTS_NOTE}
    </div>
  );
}

export const STATUS_LABELS: Record<CaseStatus, string> = {
  DRAFT: "Draft",
  UPLOADED: "Documents uploaded",
  QUEUED: "Queued for analysis",
  RUNNING: "Analysing",
  INTERRUPTED: "Interrupted",
  NEEDS_DOCS: "Needs documents",
  AGENT_FAILED: "Analysis failed",
  AWAITING_APPROVAL: "Waiting for an officer",
  SENT_BACK: "Sent back",
  APPROVED: "Approved for sanction (draft)",
  REJECTED: "Rejected",
};

/** Icons from UI guide v2 page 11. The tone comes from the .chip-<status> rule in styles.css. */
const STATUS_ICONS: Record<CaseStatus, IconName> = {
  DRAFT: "circle",
  UPLOADED: "file-text",
  QUEUED: "clock",
  RUNNING: "loader-circle",
  INTERRUPTED: "triangle-alert",
  NEEDS_DOCS: "triangle-alert",
  AGENT_FAILED: "x",
  AWAITING_APPROVAL: "circle",
  SENT_BACK: "undo-2",
  APPROVED: "check",
  REJECTED: "x",
};

/** Status shown as words; the icon and colour are extra, never the only signal. */
export function StatusChip({ status }: { status: CaseStatus }) {
  return (
    <span className={`chip chip-${status.toLowerCase()}`}>
      <Icon name={STATUS_ICONS[status]} size={14} />
      {STATUS_LABELS[status]}
    </span>
  );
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

export const NO_CASE = "This case does not exist, or it was deleted.";

/** A case that could not be read: an unknown or deleted one is said in plain words, anything else keeps its code. */
export function CaseError({ error }: { error: ApiError }) {
  return error.code === "E-API-005" ? <Message tone="note">{NO_CASE}</Message> : <ErrorNotice error={error} />;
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
    state === "checking"
      ? "Connecting to the server…"
      : state === "ok"
        ? "Connected to the server"
        : `The server does not answer (${state})`;
  return (
    <footer className="footer" aria-live="polite">
      {text}
    </footer>
  );
}

export function shortHash(hash: string): string {
  return `${hash.slice(0, 8)}…${hash.slice(-4)}`;
}
