// Case header, the review packet and the decision screen (W2-RS-03; rules in docs/architecture/web/web_design.md
// section 5). The decision panel appears only while the case awaits approval; the server decides everything.
// An evidence chip opens the evidence viewer (W3-RS-02, EvidencePanel.tsx).
// Every document-derived string is rendered as plain text by React; nothing is rendered as HTML.
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import type { CaseDetail, DecisionView, ObjectionView, ReviewPacket, RunStarted } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ErrorNotice, StatusChip, shortHash } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { formatInr, formatInrOrDash } from "../lib/formatInr";
import { DecisionPanel, EvidenceChip, KIND_LABELS, ObjectionLine } from "./DecisionPanel";
import { EvidencePanel } from "./EvidencePanel";
import { RunStart } from "./RunStart";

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
  const [evidence, setEvidence] = useState<string | null>(null);
  const [reloads, setReloads] = useState(0);
  const [lastDecision, setLastDecision] = useState<DecisionView | null>(null);
  const [lastRun, setLastRun] = useState<RunStarted | null>(null);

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
    <section aria-labelledby="case-title">
      <p>
        <Link to="/cases">← All cases</Link>
      </p>
      <h1 id="case-title">
        {detail.case_id} <StatusChip status={detail.status} />
      </h1>
      <p>
        {detail.applicant_label ?? "—"} · requested {formatInrOrDash(detail.requested_amount_paise)} · version{" "}
        {detail.case_version}
      </p>
      {canUpload && (
        <p>
          <Link to={`/cases/${encodeURIComponent(detail.case_id)}/upload`}>Upload documents</Link>
        </p>
      )}
      <RunStart caseId={detail.case_id} status={detail.status} client={client} onStarted={onStarted} />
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
      <h2>Status history</h2>
      <ol className="timeline">
        {detail.status_history.map((change) => (
          <li key={`${change.status}-${change.at}`}>
            <StatusChip status={change.status} /> {new Date(change.at).toLocaleString("en-IN")}
          </li>
        ))}
      </ol>

      {packet === null ? (
        <p className="muted">{noPacketMessage(missing)}</p>
      ) : (
        <>
          <ReviewSummary packet={packet} onEvidence={setEvidence} />
          {/* Both must say so: the case and its packet are two requests, and an interrupted case is never approvable. */}
          {detail.status === "AWAITING_APPROVAL" && packet.status === "AWAITING_APPROVAL" ? (
            <DecisionPanel
              caseId={detail.case_id}
              packet={packet}
              client={client}
              onPacket={onPacket}
              onDecided={onDecided}
              onEvidence={setEvidence}
            />
          ) : (
            <>
              <h2>Objections</h2>
              <ObjectionList objections={packet.objections} onEvidence={setEvidence} />
              <p className="muted">No decision can be made in this state.</p>
            </>
          )}
        </>
      )}

      {evidence && (
        <EvidencePanel client={client} caseId={detail.case_id} evId={evidence} onClose={() => setEvidence(null)} />
      )}
    </section>
  );
}

export function ReviewSummary({ packet, onEvidence }: { packet: ReviewPacket; onEvidence: (ev: string) => void }) {
  const { proposal, blocking, cam } = packet;
  return (
    <>
      <h2>Review packet</h2>
      <dl className="facts">
        <dt>Case version / run</dt>
        <dd>
          {packet.case_version} / {packet.run_no}
        </dd>
        <dt>Proposal hash</dt>
        <dd>
          <code>{shortHash(packet.proposal_hash)}</code>
        </dd>
        <dt>CAM hash</dt>
        <dd>
          <code>{shortHash(packet.cam_hash)}</code>
        </dd>
        <dt>Proposed amount</dt>
        <dd>
          {formatInr(proposal.amount_paise)} over {proposal.tenure_months} months, EMI {formatInr(proposal.emi_paise)},
          grade {proposal.risk_grade}
        </dd>
      </dl>

      <div className={blocking.blocked ? "error" : "ok"} role="status">
        {blocking.blocked
          ? `Blocked: ${blocking.open_objections} open objection(s) (${blocking.reasons.join(", ")}); ${blocking.open_hard} hard, ${blocking.open_critical} critical.`
          : "No open blocking objections."}
      </div>

      <h2>Credit appraisal memo (summary)</h2>
      {/* R10: every sentence shows its evidence chips; deleted sentences are shown as deleted, never hidden. */}
      <ul className="list">
        {cam.sentences.map((sentence) =>
          sentence.status === "DELETED_INSUFFICIENT_EVIDENCE" ? (
            <li key={sentence.sentence_id} className="muted">
              <strong>{sentence.section}:</strong> <del>{sentence.text}</del> (deleted: not enough evidence)
            </li>
          ) : (
            <li key={sentence.sentence_id}>
              <strong>{sentence.section}:</strong> {sentence.text}{" "}
              {sentence.ev_ids.length === 0 ? (
                <span className="tag">No evidence cited</span>
              ) : (
                sentence.ev_ids.map((ev) => <EvidenceChip key={ev} ev={ev} onOpen={onEvidence} />)
              )}
            </li>
          ),
        )}
      </ul>
      {cam.deleted_count > 0 && (
        <p className="muted">{cam.deleted_count} sentence(s) were deleted for lack of evidence.</p>
      )}
      {cam.limitations.length > 0 && (
        <>
          <h3>Limitations</h3>
          <ul className="list">
            {cam.limitations.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        </>
      )}
    </>
  );
}

function ObjectionList({ objections, onEvidence }: { objections: ObjectionView[]; onEvidence: (ev: string) => void }) {
  if (objections.length === 0) return <p>None.</p>;
  return (
    <ul className="list">
      {objections.map((objection) => (
        <ObjectionItem key={objection.objection_id} objection={objection} onEvidence={onEvidence} />
      ))}
    </ul>
  );
}

export function ObjectionItem({ objection, onEvidence }: { objection: ObjectionView; onEvidence: (ev: string) => void }) {
  return (
    <li>
      <ObjectionLine objection={objection} onEvidence={onEvidence} />
    </li>
  );
}
