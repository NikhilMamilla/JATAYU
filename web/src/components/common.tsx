// Small shared components. All data text is rendered as React text nodes (escaped), never as HTML.
import { useEffect, useState } from "react";

import type { CaseStatus } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ApiError, friendlyMessage } from "../errors";
import { Icon, type IconName } from "../ui";

export function SyntheticBanner() {
  return (
    <div className="banner" role="note">
      SYNTHETIC DATA, DECISION SUPPORT ONLY. A human credit officer makes every decision.
    </div>
  );
}

export const SEEDED_DOCUMENTS_NOTE =
  "Demo path: the prepared cases use seeded synthetic test data, not uploaded files. " +
  "A new case is read from the files you upload; the upload screen says which ones are read.";

/** Decision 63 (21 Dec): every screen that shows a case says the prepared cases run on seeded documents. Since the
 * live demo (23 Dec) a new case is read from its uploaded files, and the note says that too. */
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
  AWAITING_APPROVAL: "Awaiting approval",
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
