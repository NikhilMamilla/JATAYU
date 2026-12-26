// Case page (UI guide v2 page 15): title, decision banner, five tabs, and the decision panel on the right (W2-RS-03;
// rules in docs/architecture/web/web_design.md section 5). The decision panel appears only while the case awaits
// approval; the server decides everything. All five tab panels stay mounted and the closed ones are hidden, so a
// half-typed answer is never lost. An evidence chip opens the evidence viewer (W3-RS-02, EvidencePanel.tsx).
// Every document-derived string is rendered as plain text by React; nothing is rendered as HTML.
import { type ReactNode, useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import type { ApiClient } from "../api/client";
import type { BriefView, CaseDetail, CaseStatus, DecisionView, ReviewPacket, RunStarted, WorkflowView } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { BackLink } from "../components/BackLink";
import { CaseError, ErrorNotice, StatusChip } from "../components/common";
import { Columns } from "../components/Columns";
import { DocumentList } from "../components/DocumentList";
import { type ApiError, toApiError } from "../errors";
import { isLoadedData } from "../lib/documents";
import { whoText } from "../lib/decision";
import { formatWhen } from "../lib/when";
import { Icon, panelId, tabId, Tabs, Loader, type IconName } from "../ui";
import { DecisionBanner, NoPacketBanner } from "./case/DecisionBanner";
import { DeleteCase } from "./case/DeleteCase";
import { HistoryTab, StatusHistory } from "./case/HistoryTab";
import { MemoTab } from "./case/MemoTab";
import { MessageBox } from "./case/MessageBox";
import { NextStep } from "./case/NextStep";
import { ObjectionsTab, openCount } from "./case/ObjectionsTab";
import { RulesTab } from "./case/RulesTab";
import { ChangesBox } from "./case/ChangesBox";
import { SummaryTab } from "./case/SummaryTab";
import { LinkNote, ToolsTab } from "./case/ToolsTab";
import { ReadAloud } from "./case/ReadAloud";
import { PrintMemo } from "./memo/PrintMemo";
import { DecisionPanel, KIND_LABELS } from "./DecisionPanel";
import { AskCase, starters } from "./AskPanel";
import { EvidencePanel } from "./EvidencePanel";
import { RunStart } from "./RunStart";
import { useDecision } from "./useDecision";

export type CaseDetailState =
  | { kind: "loading" }
  | { kind: "error"; error: ApiError }
  | {
      kind: "ready";
      detail: CaseDetail;
      packet: ReviewPacket | null;
      missing?: readonly string[];
      /** For the documents. Null when they could not be read: the rest of the page still works. */
      workflow?: WorkflowView | null;
    };
type State = CaseDetailState;

/** What the server says is missing when there is no review packet (R-RS-04: E-API-008 with `details.missing`, a
 * comma list of RUN, or of LOAN_PROPOSAL and CAM_VERSION). Unknown names are kept so they still show. */
export function missingParts(error: ApiError): string[] {
  const raw = error.details.missing ?? "";
  return raw.split(",").filter((part) => part !== "");
}

const NEEDS_DOCS_MESSAGE =
  "The business's own bank statement is missing. Without it no agent can check the money, so the case stopped at Intake. " +
  "Nothing can be approved until it is added.";

const BANK_ADDED_MESSAGE =
  "The case stopped at Intake because the bank statement was missing. It has been added since, so the agents can start again.";

function hasBank(workflow: WorkflowView | null): boolean {
  return (workflow?.documents ?? []).some((d) => d.doc_type === "BANK_STATEMENT");
}

/** The line shown instead of the packet. There is nothing to approve, so no Approve button is ever shown with it. */
export function noPacketMessage(missing: readonly string[], status?: CaseStatus, bankIsHere = false): string {
  if (status === "NEEDS_DOCS") return bankIsHere ? BANK_ADDED_MESSAGE : NEEDS_DOCS_MESSAGE;
  if (status !== undefined && LIVE_STATUSES.has(status)) return "The agents are working on this case. The result comes by itself.";
  if (missing.includes("RUN")) return "No agent has worked on this case yet. Add the documents, then start the analysis.";
  if (missing.length === 0) return "The agents have not finished this case yet.";
  return "The agents could not work out a loan from these documents, so there is nothing to approve.";
}

/** A freshly loaded packet (after a stale refusal) replaces the old one, and the header's case version follows it,
 * so the page never shows two versions at once (found in the W2-RS-03 browser run, Mon 7 Dec). */
export function withFreshPacket(prev: State, packet: ReviewPacket): State {
  if (prev.kind !== "ready") return prev;
  return { ...prev, packet, detail: { ...prev.detail, case_version: packet.case_version } };
}

/** While the worker has the case, the page reloads it quietly every POLL_MS (Wed 23 Dec, live demo). */
export const POLL_MS = 3000;
export const LIVE_STATUSES: ReadonlySet<CaseStatus> = new Set<CaseStatus>(["QUEUED", "RUNNING"]);

type ReadyState = Extract<State, { kind: "ready" }>;

/** One load of the case and its packet. No packet yet is not an error: the server says what is missing. */
export async function loadCase(
  client: Pick<ApiClient, "getCase" | "getReview"> & Partial<Pick<ApiClient, "getWorkflow">>,
  caseId: string,
  documents = false,
): Promise<ReadyState> {
  const [detail, review, workflow] = await Promise.all([
    client.getCase(caseId),
    client.getReview(caseId).catch((err: unknown) => {
      const error = toApiError(err);
      if (error.code === "E-API-008") return missingParts(error);
      throw error;
    }),
    documents && client.getWorkflow ? client.getWorkflow(caseId).catch(() => null) : null,
  ]);
  return Array.isArray(review)
    ? { kind: "ready", detail, packet: null, missing: review, workflow }
    : { kind: "ready", detail, packet: review, workflow };
}

export function CaseDetailPage() {
  const { caseId = "" } = useParams();
  const { client, session } = useAuth();
  const navigate = useNavigate();
  const canUpload = session?.user.role === "officer" || session?.user.role === "admin";
  const [state, setState] = useState<State>({ kind: "loading" });
  const [evidenceIds, setEvidenceIds] = useState<string[]>([]);
  const [reloads, setReloads] = useState(0);
  const [lastDecision, setLastDecision] = useState<DecisionView | null>(null);
  const [lastRun, setLastRun] = useState<RunStarted | null>(null);
  const [tab, setTab] = useState<CaseTab>("summary");
  const [brief, setBrief] = useState<BriefView | null>(null);
  const [refreshError, setRefreshError] = useState<ApiError | null>(null);

  useEffect(() => {
    let active = true;
    setState({ kind: "loading" });
    setRefreshError(null);
    loadCase(client, caseId, true)
      .then((next) => active && setState(next))
      .catch((err: unknown) => active && setState({ kind: "error", error: toApiError(err) }));
    return () => {
      active = false;
    };
  }, [client, caseId, reloads]);

  const finished = state.kind === "ready" && !LIVE_STATUSES.has(state.detail.status);
  useEffect(() => {
    if (!finished || !client.getBrief) return;
    let active = true;
    setBrief(null);
    client.getBrief(caseId).then((b) => active && setBrief(b), () => undefined); // extra help: the page works without it
    return () => { active = false; };
  }, [client, caseId, finished, reloads]);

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
  /** A chip hands over its evidence ids; the viewer lists them all and shows the chosen one (guide v2 page 18). */
  const onEvidence = useCallback((ids: string[]) => setEvidenceIds(ids), []);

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

  // Quiet refresh while the worker has the case: the page stays as it is (no "Loading case…", no jump) and only the
  // new answer replaces the old one. It stops when the status changes, when the page is left, or on an error, and it
  // never runs while a decision is possible, so text the officer typed is never lost.
  const live = ready !== null && !canDecide && refreshError === null && LIVE_STATUSES.has(ready.detail.status);
  useEffect(() => {
    if (!live) return;
    let active = true;
    const timer = window.setTimeout(() => {
      loadCase(client, caseId, true)
        .then((next) => {
          if (!active) return;
          if (!LIVE_STATUSES.has(next.detail.status)) setLastRun(null); // the queued run has finished
          setState(next);
        })
        .catch((err: unknown) => active && setRefreshError(toApiError(err)));
    }, POLL_MS);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [live, client, caseId, state]);

  if (state.kind === "loading") return <Loader kind="page">Opening the case…</Loader>;
  if (state.kind === "error") {
    return (
      <section>
        <BackLink />
        <CaseError error={state.error} />
      </section>
    );
  }

  const { detail, packet, missing = [], workflow = null } = state;
  const open = UPLOAD_FROM.has(detail.status) && !isLoadedData(workflow?.documents ?? []);
  const name = detail.applicant_label ?? detail.case_id;
  return (
    <section aria-labelledby="case-title" className="case-page">
      <BackLink />
      {/* Page title (guide v2 page 15): the case id small above the business name; both inside #case-title. */}
      <h1 id="case-title" className="case-title">
        <span className="case-id">{detail.case_id}</span> <span className="case-name">{detail.applicant_label ?? "—"}</span>{" "}
        <StatusChip status={detail.status} />
      </h1>
      <div className="case-actions">
        <AskCase caseId={detail.case_id} client={client} questions={starters(detail.status, packet?.blocking.blocked ?? false, packet !== null)} onEvidence={onEvidence} />
        {detail.current_run_no !== null && detail.current_run_no !== undefined && (
          <p className="steps-link">
            <Link className="btn" to={`/cases/${encodeURIComponent(detail.case_id)}/steps`}>
              {LIVE_STATUSES.has(detail.status) ? "Watch the agents work" : "See what each agent did, step by step"}{" "}
              <Icon name="chevron-right" />
            </Link>
          </p>
        )}
        {canUpload && open && (packet !== null || workflow === null) && (
          <p>
            <Link to={`/cases/${encodeURIComponent(detail.case_id)}/upload`}>Upload documents</Link>
          </p>
        )}
        {packet !== null && <ReadAloud caseId={detail.case_id} client={client} />}
        {canUpload && <RunStart caseId={detail.case_id} status={detail.status} client={client} onStarted={onStarted} />}
        {canUpload && <DeleteCase detail={detail} client={client} onDeleted={() => navigate("/cases")} />}
      </div>
      {live && (
        <p className="muted case-live" role="status">
          The analysis has not finished yet. This page updates itself every {POLL_MS / 1000} seconds.
        </p>
      )}
      {refreshError && (
        <div className="case-live">
          <p className="muted">The page stopped updating itself. Reload the page to see the latest state.</p>
          <ErrorNotice error={refreshError} />
        </div>
      )}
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

      {brief !== null && brief.links.length > 0 && (
        <div className="notice case-links" role="note"><strong>Seen in another case.</strong> <LinkNote links={brief.links.slice(0, 3)} /></div>
      )}

      {packet === null ? (
        <>
          <NoPacketBanner detail={detail} message={noPacketMessage(missing, detail.status, hasBank(workflow))} />
          <div className="case-layout case-layout-single">
            <div className="case-main">
              {workflow !== null && open && <NextStep detail={detail} workflow={workflow} canUpload={canUpload} client={client} />}
              {workflow !== null && !open && workflow.documents.length > 0 && (
                <section className="box">
                  <h2 className="box-title">Documents</h2>
                  <DocumentList documents={workflow.documents} caseId={detail.case_id} client={client} />
                </section>
              )}
              {finished && "getMessageBox" in client && <MessageBox caseId={detail.case_id} client={client} />}
              {finished && brief !== null && brief.asks.length + brief.reuse.length + brief.links.length > 0 && <ToolsTab caseId={detail.case_id} packet={null} client={client} onEvidence={onEvidence} brief={brief} />}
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
            mayDecide={canUpload}
          />
          <Columns className="case-layout">
            <div className="case-main">
              {finished && !canDecide && "getMessageBox" in client && <MessageBox caseId={detail.case_id} client={client} />}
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
                {(detail.current_run_no ?? 0) > 1 && "getChanges" in client && <ChangesBox caseId={detail.case_id} runNo={detail.current_run_no!} client={client} />}
                <SummaryTab packet={packet} detail={detail} onEvidence={onEvidence} />
              </CasePanel>
              <CasePanel id="rules" active={tab}>
                <RulesTab packet={packet} detail={detail} onEvidence={onEvidence} />
              </CasePanel>
              <CasePanel id="memo" active={tab}>
                <MemoTab packet={packet} detail={detail} onEvidence={onEvidence} print={<PrintMemo caseId={detail.case_id} client={client} />} />
              </CasePanel>
              <CasePanel id="objections" active={tab}>
                <ObjectionsTab
                  packet={packet}
                  detail={detail}
                  onEvidence={onEvidence}
                  decision={canDecide && canUpload ? decision : null}
                />
              </CasePanel>
              <CasePanel id="documents" active={tab}>
                <h2>Documents</h2>
                {workflow === null ? (
                  <p className="muted">The list of documents could not be read. Reload the page.</p>
                ) : (
                  <DocumentList documents={workflow.documents} caseId={detail.case_id} client={client} />
                )}
              </CasePanel>
              <CasePanel id="tools" active={tab}>
                {tab === "tools" && <ToolsTab caseId={detail.case_id} packet={packet} client={client} onEvidence={onEvidence} brief={brief} showWay={canDecide && canUpload} />}
              </CasePanel>
              <CasePanel id="history" active={tab}>
                <HistoryTab packet={packet} detail={detail} onEvidence={onEvidence} />
              </CasePanel>
            </div>
            {canDecide && canUpload ? (
              <DecisionPanel packet={packet} decision={decision} name={name} />
            ) : canDecide ? (
              <div className="decision-panel decision-panel-none">
                <p className="muted">An officer decides this case.</p>
              </div>
            ) : (
              <DecidedPanel detail={detail} />
            )}
          </Columns>
        </>
      )}

      {evidenceIds.length > 0 && (
        <EvidencePanel
          key={evidenceIds.join(" ")}
          client={client}
          caseId={detail.case_id}
          evIds={evidenceIds}
          onClose={() => setEvidenceIds([])}
        />
      )}
    </section>
  );
}

/** The cases that can start a run again are the ones that can take a document (the server's list, api/deps.py). */
export const UPLOAD_FROM: ReadonlySet<CaseStatus> = new Set<CaseStatus>([
  "DRAFT",
  "UPLOADED",
  "SENT_BACK",
  "AGENT_FAILED",
  "NEEDS_DOCS",
  "INTERRUPTED",
]);

/** The right side once nothing can be decided: the recorded decision with its reason, or why there is none yet. */
function DecidedPanel({ detail }: { detail: CaseDetail }) {
  const decided = detail.last_decision;
  if (!decided || !DECIDED.has(detail.status)) {
    return (
      <div className="decision-panel decision-panel-none">
        <p className="muted">A decision is possible once the agents have finished.</p>
      </div>
    );
  }
  return (
    <section className="card decision-panel" aria-labelledby="decided-title">
      <h2 id="decided-title">{DECIDED.get(detail.status)}</h2>
      <dl className="facts">
        <dt>By</dt>
        <dd>{whoText(decided)}</dd>
        <dt>When</dt>
        <dd>{formatWhen(decided.decided_at)}</dd>
      </dl>
      <h3>Reason</h3>
      {decided.reason_text.trim() === "" ? (
        <p className="muted">None was written. An approval with nothing to answer does not need one.</p>
      ) : (
        <blockquote className="decided-reason">{decided.reason_text}</blockquote>
      )}
      <p className="muted">A decision is final. It is also in the audit trail.</p>
    </section>
  );
}

const DECIDED: ReadonlyMap<CaseStatus, string> = new Map<CaseStatus, string>([
  ["APPROVED", "Approved"],
  ["REJECTED", "Rejected"],
  ["SENT_BACK", "Sent back"],
]);

type CaseTab = "summary" | "rules" | "memo" | "objections" | "documents" | "tools" | "history";

const CASE_TABS: { id: CaseTab; label: string; icon: IconName }[] = [
  { id: "summary", icon: "layout-grid", label: "Summary" },
  { id: "rules", icon: "list-checks", label: "Rules" },
  { id: "memo", icon: "file-text", label: "Memo" },
  { id: "objections", icon: "triangle-alert", label: "Objections" },
  { id: "documents", icon: "folder", label: "Documents" },
  { id: "tools", icon: "sliders", label: "Tools" },
  { id: "history", icon: "history", label: "History" },
];

/** Every panel stays mounted; a closed one only gets the hidden attribute. */
function CasePanel({ id, active, children }: { id: CaseTab; active: CaseTab; children: ReactNode }) {
  return (
    <div role="tabpanel" id={panelId(id)} aria-labelledby={tabId(id)} hidden={id !== active} className="tabpanel">
      {children}
    </div>
  );
}
