// Case page (UI guide v2 page 15): title, decision banner, five tabs, and the decision panel on the right (W2-RS-03;
// rules in docs/architecture/web/web_design.md section 5). The decision panel appears only while the case awaits
// approval; the server decides everything. All five tab panels stay mounted and the closed ones are hidden, so a
// half-typed answer is never lost. An evidence chip opens the evidence viewer (W3-RS-02, EvidencePanel.tsx).
// Every document-derived string is rendered as plain text by React; nothing is rendered as HTML.
import { type ReactNode, useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import type { CaseDetail, DecisionView, ReviewPacket, RunStarted } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ErrorNotice, StatusChip } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { panelId, tabId, Tabs } from "../ui";
import { DecisionBanner, NoPacketBanner } from "./case/DecisionBanner";
import { HistoryTab, StatusHistory } from "./case/HistoryTab";
import { MemoTab } from "./case/MemoTab";
import { ObjectionsTab, openCount } from "./case/ObjectionsTab";
import { EvidenceChip } from "./case/parts";
import { RulesTab } from "./case/RulesTab";
import { SummaryTab } from "./case/SummaryTab";
import { DecisionPanel, KIND_LABELS } from "./DecisionPanel";
import { EvidencePanel } from "./EvidencePanel";
import { RunStart } from "./RunStart";
import { useDecision } from "./useDecision";

export type CaseDetailState =
  | { kind: "loading" }
  | { kind: "error"; error: ApiError }
  | { kind: "ready"; detail: CaseDetail; packet: ReviewPacket | null; missing?: readonly string[] };
type State = CaseDetailState;

/** What the server says is missing when there is no review packet (R-RS-04: E-API-008 with `details.missing`, a
 * comma list of RUN, or of LOAN_PROPOSAL and CAM_VERSION). Unknown names are kept so they still show. */
export function missingParts(error: ApiError): string[] {
  const raw = error.details.missing ?? "";
  return raw.split(",").filter((part) => part !== "");
}

const PART_LABELS: Readonly<Record<string, string>> = {
  LOAN_PROPOSAL: "no loan proposal",
  CAM_VERSION: "no CAM",
};

/** The line shown instead of the packet. There is nothing to approve, so no Approve button is ever shown with it. */
export function noPacketMessage(missing: readonly string[]): string {
  if (missing.length === 0) return "No review packet yet: the analysis has not produced one in this state.";
  if (missing.includes("RUN")) return "No review packet yet: no analysis run has finished for this case.";
  const parts = missing.map((part) => PART_LABELS[part] ?? part).join(" and ");
  return `No review packet yet: this run has ${parts}, so there is nothing to approve.`;
}

/** A freshly loaded packet (after a stale refusal) replaces the old one, and the header's case version follows it,
 * so the page never shows two versions at once (found in the W2-RS-03 browser run, Mon 7 Dec). */
export function withFreshPacket(prev: State, packet: ReviewPacket): State {
  if (prev.kind !== "ready") return prev;
  return { ...prev, packet, detail: { ...prev.detail, case_version: packet.case_version } };
}

export function CaseDetailPage() {
  const { caseId = "" } = useParams();
  const { client, session } = useAuth();
  const canUpload = session?.user.role === "officer" || session?.user.role === "admin";
  const [state, setState] = useState<State>({ kind: "loading" });
  const [evidenceIds, setEvidenceIds] = useState<string[]>([]);
  const [evidence, setEvidence] = useState<string | null>(null);
  const [reloads, setReloads] = useState(0);
  const [lastDecision, setLastDecision] = useState<DecisionView | null>(null);
  const [lastRun, setLastRun] = useState<RunStarted | null>(null);
  const [tab, setTab] = useState<CaseTab>("summary");

  useEffect(() => {
    let active = true;
    setState({ kind: "loading" });
    Promise.all([
      client.getCase(caseId),
      client.getReview(caseId).catch((err: unknown) => {
        const error = toApiError(err);
        if (error.code === "E-API-008") return missingParts(error); // no packet yet: the server says what is missing
        throw error;
      }),
    ])
      .then(
        ([detail, review]) =>
          active &&
          setState(
            Array.isArray(review)
              ? { kind: "ready", detail, packet: null, missing: review }
              : { kind: "ready", detail, packet: review },
          ),
      )
      .catch((err: unknown) => active && setState({ kind: "error", error: toApiError(err) }));
    return () => {
      active = false;
    };
  }, [client, caseId, reloads]);

  const onPacket = useCallback(
    (packet: ReviewPacket) => setState((prev) => withFreshPacket(prev, packet)),
    [],
  );
  const onDecided = useCallback((decision: DecisionView) => {
    setLastDecision(decision);
    setReloads((n) => n + 1);
  }, []);
  const onStarted = useCallback((run: RunStarted) => {
    setLastDecision(null);
    setLastRun(run);
    setReloads((n) => n + 1);
  }, []);
  /** One id opens the viewer at once; several are listed and opened one at a time. */
  const onEvidence = useCallback((ids: string[]) => {
    setEvidenceIds(ids);
    setEvidence(ids.length === 1 ? (ids[0] ?? null) : null);
  }, []);

  const ready = state.kind === "ready" ? state : null;
  // Both must say so: the case and its packet are two requests, and an interrupted case is never approvable.
  const canDecide =
    ready !== null &&
    ready.packet !== null &&
    ready.detail.status === "AWAITING_APPROVAL" &&
    ready.packet.status === "AWAITING_APPROVAL";
  const decision = useDecision({
    caseId: ready?.detail.case_id ?? caseId,
    packet: canDecide ? (ready?.packet ?? null) : null,
    client,
    onPacket,
    onDecided,
    resetKey: `${caseId}#${reloads}`,
  });

  if (state.kind === "loading") return <p aria-live="polite">Loading case…</p>;
  if (state.kind === "error") {
    return (
      <section>
        <p>
          <Link to="/cases">← All cases</Link>
        </p>
        <ErrorNotice error={state.error} />
      </section>
    );
  }

  const { detail, packet, missing = [] } = state;
  return (
    <section aria-labelledby="case-title" className="case-page">
      <p>
        <Link to="/cases">← All cases</Link>
      </p>
      {/* Page title (guide v2 page 15): the case id small above the business name; both inside #case-title. */}
      <h1 id="case-title" className="case-title">
        <span className="case-id">{detail.case_id}</span> <span className="case-name">{detail.applicant_label ?? "—"}</span>{" "}
        <StatusChip status={detail.status} />
      </h1>
      <div className="case-actions">
        <p className="case-meta">Case version {detail.case_version}</p>
        {canUpload && (
          <p>
            <Link to={`/cases/${encodeURIComponent(detail.case_id)}/upload`}>Upload documents</Link>
          </p>
        )}
        <RunStart caseId={detail.case_id} status={detail.status} client={client} onStarted={onStarted} />
      </div>
      {lastRun && (
        <div className="ok" role="status">
          Run {lastRun.run_no} is queued for analysis.
        </div>
      )}
      {lastDecision && (
        <div className="ok" role="status">
          Decision recorded: {KIND_LABELS[lastDecision.kind]} · decision {lastDecision.decision_id}
          {lastDecision.kind === "APPROVE" ? " · Sanction (draft)" : ""}
        </div>
      )}

      {packet === null ? (
        <>
          <NoPacketBanner detail={detail} message={noPacketMessage(missing)} />
          <div className="case-layout case-layout-single">
            <div className="case-main">
              <StatusHistory detail={detail} />
            </div>
          </div>
        </>
      ) : (
        <>
          <DecisionBanner
            packet={packet}
            detail={detail}
            onEvidence={onEvidence}
            decision={decision}
            canDecide={canDecide}
          />
          <div className="case-layout">
            <div className="case-main">
              <Tabs
                label="Case sections"
                tabs={CASE_TABS.map((t) =>
                  t.id === "objections"
                    ? { ...t, count: openCount(canDecide ? decision.objections : packet.objections) }
                    : t,
                )}
                active={tab}
                onChange={(id) => setTab(id as CaseTab)}
              />
              <CasePanel id="summary" active={tab}>
                <SummaryTab packet={packet} detail={detail} onEvidence={onEvidence} />
              </CasePanel>
              <CasePanel id="rules" active={tab}>
                <RulesTab packet={packet} detail={detail} onEvidence={onEvidence} />
              </CasePanel>
              <CasePanel id="memo" active={tab}>
                <MemoTab packet={packet} detail={detail} onEvidence={onEvidence} />
              </CasePanel>
              <CasePanel id="objections" active={tab}>
                <ObjectionsTab
                  packet={packet}
                  detail={detail}
                  onEvidence={onEvidence}
                  decision={canDecide ? decision : null}
                />
              </CasePanel>
              <CasePanel id="history" active={tab}>
                <HistoryTab packet={packet} detail={detail} onEvidence={onEvidence} />
              </CasePanel>
            </div>
            {canDecide ? (
              <DecisionPanel packet={packet} decision={decision} />
            ) : (
              <div className="decision-panel decision-panel-none">
                <p className="muted">No decision can be made in this state.</p>
              </div>
            )}
          </div>
        </>
      )}

      {evidenceIds.length > 1 && (
        <div className="evidence-list" role="group" aria-label="Evidence to open">
          <p>
            {evidenceIds.length} sources. Open one at a time:{" "}
            {evidenceIds.map((ev) => (
              <EvidenceChip key={ev} ev={ev} onOpen={() => setEvidence(ev)} />
            ))}
          </p>
        </div>
      )}
      {evidence && (
        <EvidencePanel client={client} caseId={detail.case_id} evId={evidence} onClose={() => setEvidence(null)} />
      )}
    </section>
  );
}

type CaseTab = "summary" | "rules" | "memo" | "objections" | "history";

const CASE_TABS: { id: CaseTab; label: string }[] = [
  { id: "summary", label: "Summary" },
  { id: "rules", label: "Rules" },
  { id: "memo", label: "Memo" },
  { id: "objections", label: "Objections" },
  { id: "history", label: "History" },
];

/** Every panel stays mounted; a closed one only gets the hidden attribute. */
function CasePanel({ id, active, children }: { id: CaseTab; active: CaseTab; children: ReactNode }) {
  return (
    <div role="tabpanel" id={panelId(id)} aria-labelledby={tabId(id)} hidden={id !== active} className="tabpanel">
      {children}
    </div>
  );
}
