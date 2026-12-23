// Decision panel (W2-RS-03). The rules are docs/architecture/web/web_design.md section 5, tagged R1..R12 below.
// The store decides every decision; this panel only shows what the officer is deciding on, collects the officer's
// words and shows the server's answer. Nothing here moves money: approval creates a draft sanction record only.
// State and server calls live in useDecision (shared with the Objections tab). Every document-derived string is
// rendered as plain text by React (R11). The officer's identity is never sent (R12).
import type { ApiClient } from "../api/client";
import type { DecisionRequestBody, PolicyResultView, ReviewPacket } from "../api/types";
import { ErrorNotice, shortHash } from "../components/common";
import { SubmitOnceButton } from "../lib/idempotency";
import type { Decision } from "./useDecision";

export type DecisionClient = Pick<ApiClient, "getReview" | "answerObjection" | "submitDecision">;
export type DecisionKind = DecisionRequestBody["kind"];

/** Minimum length of an objection answer and of a written reason (the API requires 10 for answers). */
export const MIN_TEXT = 10;

export const KIND_LABELS: Record<DecisionKind, string> = {
  APPROVE: "Approve for sanction",
  REJECT: "Reject",
  SEND_BACK: "Send back",
};

const RESULT_LABELS: Record<DecisionKind, string> = {
  APPROVE: "Approved for sanction. A sanction (draft) record was created; nothing else happens automatically.",
  REJECT: "Rejected.",
  SEND_BACK: "Sent back for more information.",
};

type Binding = Pick<ReviewPacket, "case_version" | "run_no" | "proposal_hash" | "cam_hash">;

export function bindingOf(packet: ReviewPacket): Binding {
  return {
    case_version: packet.case_version,
    run_no: packet.run_no,
    proposal_hash: packet.proposal_hash,
    cam_hash: packet.cam_hash,
  };
}

/** R7: which of the four binding values changed, in words ("case version 3 to 4"). */
export function changedBindings(before: Binding, after: Binding): string[] {
  const changes: string[] = [];
  if (before.case_version !== after.case_version)
    changes.push(`case version ${before.case_version} to ${after.case_version}`);
  if (before.run_no !== after.run_no) changes.push(`run ${before.run_no} to ${after.run_no}`);
  if (before.proposal_hash !== after.proposal_hash)
    changes.push(`proposal ${shortHash(before.proposal_hash)} to ${shortHash(after.proposal_hash)}`);
  if (before.cam_hash !== after.cam_hash)
    changes.push(`memo ${shortHash(before.cam_hash)} to ${shortHash(after.cam_hash)}`);
  return changes;
}

/** R8: a HARD policy rule that failed or could not be checked makes approval impossible (E-DEC-006). */
export function hardPolicyBlocks(packet: ReviewPacket): PolicyResultView[] {
  return packet.policy_results.filter((r) => r.rule_kind === "HARD" && r.outcome !== "PASS");
}

interface PanelProps {
  packet: ReviewPacket;
  /** The object useDecision returns; the Objections tab gets the same one. */
  decision: Decision;
}

export function DecisionPanel({ packet, decision }: PanelProps) {
  const {
    objections,
    hardBlocks,
    blocked,
    locked,
    answeredOverridable,
    reason,
    setReason,
    reasonOk,
    error,
    changes,
    needsReview,
    confirmReviewed,
    result,
    submit,
  } = decision;
  // Counts of what is still open on this screen, by class; the server's objections, counted, never judged.
  const open = objections.filter((o) => o.status === "OPEN");
  const openHard = open.filter((o) => o.blocker_class === "HARD").length;
  const openOverridable = open.length - openHard;

  return (
    <section aria-labelledby="decision-title" className="card decision-panel">
      <h2 id="decision-title">Your decision</h2>

      <p className="decision-counts" aria-label="Open objections">
        <span className={`chip chip-tone-${openHard > 0 ? "solid" : "muted"}`}>Hard {openHard}</span>{" "}
        <span className={`chip chip-tone-${openOverridable > 0 ? "warn" : "muted"}`}>Overridable {openOverridable}</span>
      </p>

      {/* R1: the four binding values, exactly as in the packet on screen. Version and run stay in view on one line,
          above the buttons; the two hashes are folded under Technical details, below the buttons. */}
      <div className="binding" role="group" aria-label="Binding values">
        <dl className="facts binding-line">
          <dt>Case version</dt>
          <dd>{packet.case_version}</dd>
          <dt>Run</dt>
          <dd>{packet.run_no}</dd>
        </dl>
      </div>

      {changes !== null && (
        <div className="error" role="alert">
          <p>
            The case changed after you opened it. Changed: {changes.length > 0 ? changes.join("; ") : "nothing visible"}.
            The latest version is shown above. Review it again before deciding.
          </p>
          {needsReview && (
            <button type="button" onClick={confirmReviewed}>
              I have reviewed version {packet.case_version}
            </button>
          )}
        </div>
      )}

      {hardBlocks.length > 0 ? (
        <p role="status">
          Approval is not possible: hard policy rule(s) {hardBlocks.map((r) => r.rule_id).join(", ")} failed or could
          not be checked. You can reject or send back.
        </p>
      ) : blocked ? (
        <p role="status">
          Approve for sanction is unavailable: {packet.blocking.open_objections} open objection(s) (
          {packet.blocking.open_hard} hard, {packet.blocking.open_critical} critical). The server checks this too.
        </p>
      ) : (
        <p className="muted">Approving creates a draft sanction record. No money moves.</p>
      )}

      <label htmlFor="decision-reason">
        Reason (required for Reject and Send back
        {answeredOverridable ? ", and for Approve because an objection on this case was answered" : ""}; at least{" "}
        {MIN_TEXT} characters)
      </label>
      <textarea
        id="decision-reason"
        value={reason}
        maxLength={2000}
        disabled={locked}
        onChange={(event) => setReason(event.target.value)}
      />

      <div className="actions">
        {hardBlocks.length === 0 && (
          <SubmitOnceButton className="btn-main" onSubmit={() => submit("APPROVE")} disabled={locked || blocked}>
            {KIND_LABELS.APPROVE}
          </SubmitOnceButton>
        )}
        <SubmitOnceButton className="btn-danger" onSubmit={() => submit("REJECT")} disabled={locked || !reasonOk}>
          {KIND_LABELS.REJECT}
        </SubmitOnceButton>
        <SubmitOnceButton onSubmit={() => submit("SEND_BACK")} disabled={locked || !reasonOk}>
          {KIND_LABELS.SEND_BACK}
        </SubmitOnceButton>
      </div>

      <details className="tech" aria-label="Binding hashes">
        <summary>Technical details</summary>
        <dl className="facts">
          <dt>Proposal</dt>
          <dd>
            <code>{shortHash(packet.proposal_hash)}</code>
          </dd>
          <dt>Memo</dt>
          <dd>
            <code>{shortHash(packet.cam_hash)}</code>
          </dd>
        </dl>
      </details>

      {error && (
        <>
          <ErrorNotice error={error} />
          {error.code === "E-DEC-002" && (
            <p className="muted">
              Open objections: {packet.blocking.open_objections} ({packet.blocking.open_hard} hard,{" "}
              {packet.blocking.open_critical} critical).
            </p>
          )}
          {error.retryable && <p className="muted">You can try again; the same request will be sent.</p>}
        </>
      )}

      {result && (
        <div className="ok" role="status">
          <p>Decision recorded: {RESULT_LABELS[result.kind]}</p>
          <p className="muted">
            Decision {result.decision_id} · case version {result.case_version}
          </p>
        </div>
      )}
    </section>
  );
}
