// Case header + a read-only summary of the review packet. Week 1: no decision buttons yet
// (the decision screen is Week 2/3; its rules are in docs/architecture/web/web_design.md).
// Every document-derived string is rendered as plain text by React; nothing is rendered as HTML.
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import type { CaseDetail, ObjectionView, ReviewPacket } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ErrorNotice, StatusChip, shortHash } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { formatInr, formatInrOrDash } from "../lib/formatInr";

type State =
  | { kind: "loading" }
  | { kind: "error"; error: ApiError }
  | { kind: "ready"; detail: CaseDetail; packet: ReviewPacket | null };

export function CaseDetailPage() {
  const { caseId = "" } = useParams();
  const { client } = useAuth();
  const [state, setState] = useState<State>({ kind: "loading" });
  const [evidence, setEvidence] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setState({ kind: "loading" });
    Promise.all([
      client.getCase(caseId),
      client.getReview(caseId).catch((err: unknown) => {
        const error = toApiError(err);
        if (error.code === "E-API-008") return null; // no packet yet in this state
        throw error;
      }),
    ])
      .then(([detail, packet]) => active && setState({ kind: "ready", detail, packet }))
      .catch((err: unknown) => active && setState({ kind: "error", error: toApiError(err) }));
    return () => {
      active = false;
    };
  }, [client, caseId]);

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

  const { detail, packet } = state;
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
      <h2>Status history</h2>
      <ol className="timeline">
        {detail.status_history.map((change) => (
          <li key={`${change.status}-${change.at}`}>
            <StatusChip status={change.status} /> {new Date(change.at).toLocaleString("en-IN")}
          </li>
        ))}
      </ol>

      {packet === null ? (
        <p className="muted">No review packet yet: the analysis has not produced one in this state.</p>
      ) : (
        <ReviewSummary packet={packet} onEvidence={setEvidence} />
      )}

      {evidence && (
        <aside className="card" aria-label="Evidence viewer">
          <h2>Evidence {evidence}</h2>
          <p className="muted">
            Placeholder: the evidence viewer arrives in Week 2 with the evidence endpoint (Hansika).
          </p>
          <button type="button" onClick={() => setEvidence(null)}>
            Close
          </button>
        </aside>
      )}
    </section>
  );
}

function ReviewSummary({ packet, onEvidence }: { packet: ReviewPacket; onEvidence: (ev: string) => void }) {
  const { proposal, blocking } = packet;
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

      <h2>Objections</h2>
      {packet.objections.length === 0 ? (
        <p>None.</p>
      ) : (
        <ul className="list">
          {packet.objections.map((objection) => (
            <ObjectionItem key={objection.objection_id} objection={objection} onEvidence={onEvidence} />
          ))}
        </ul>
      )}

      <h2>Credit appraisal memo (summary)</h2>
      <ul className="list">
        {packet.cam.sentences.map((sentence) => (
          <li key={sentence.sentence_id}>
            <strong>{sentence.section}:</strong> {sentence.text}{" "}
            {sentence.ev_ids.map((ev) => (
              <EvidenceChip key={ev} ev={ev} onOpen={onEvidence} />
            ))}
          </li>
        ))}
      </ul>

      <h2>Decision</h2>
      <p className="muted">
        The decision screen (Approve for sanction / Reject / Send back) is built in Week 2/3. A human officer
        decides; approval creates a draft sanction record only.
      </p>
    </>
  );
}

export function ObjectionItem({ objection, onEvidence }: { objection: ObjectionView; onEvidence: (ev: string) => void }) {
  return (
    <li>
      <span className="tag">{objection.blocker_class}</span> <span className="tag">{objection.severity}</span>{" "}
      <span className="tag">{objection.status}</span> {objection.text}{" "}
      {objection.ev_ids.map((ev) => (
        <EvidenceChip key={ev} ev={ev} onOpen={onEvidence} />
      ))}
      {objection.answer_text ? <p className="muted">Answer: {objection.answer_text}</p> : null}
    </li>
  );
}

function EvidenceChip({ ev, onOpen }: { ev: string; onOpen: (ev: string) => void }) {
  return (
    <button type="button" className="evidence" onClick={() => onOpen(ev)} aria-label={`Open evidence ${ev}`}>
      {ev}
    </button>
  );
}
