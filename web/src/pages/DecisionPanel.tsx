// Decision panel (W2-RS-03). The rules are docs/architecture/web/web_design.md section 5, tagged R1..R12 below.
// The store decides every decision; this panel only shows what the officer is deciding on, collects the officer's
// words and shows the server's answer. Nothing here moves money: approval creates a draft sanction record only.
// State and server calls live in useDecision (shared with the Objections tab). Every document-derived string is
// rendered as plain text by React (R11). The officer's identity is never sent (R12).
import { type ReactNode, useState } from "react";
import { flushSync } from "react-dom";

import type { ApiClient } from "../api/client";
import type { DecisionRequestBody, PolicyResultView, ReviewPacket } from "../api/types";
import { ErrorNotice, shortHash } from "../components/common";
import { ConfirmBox } from "../components/ConfirmBox";
import { readyReasons } from "../lib/readyReasons";
import { ruleWords } from "../lib/words";
import { Icon } from "../ui";
import { rupeesText } from "./case/MoneyCircle";
import type { CaseTab } from "./case/types";
import type { Decision } from "./useDecision";

export type DecisionClient = Pick<ApiClient, "getReview" | "answerObjection" | "submitDecision">;
export type DecisionKind = DecisionRequestBody["kind"];

/** Minimum length of an objection answer and of a written reason (the API requires 10 for answers). */
export const MIN_TEXT = 10;

export const KIND_LABELS: Record<DecisionKind, string> = {
  APPROVE: "Sign and approve",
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
  /** The signed-in user opened this case, so somebody else has to approve it (E-DEC-008; the server checks it too). */
  own?: boolean;
  /** The business, for the question before a decision. */
  name?: string | null;
  /** Opens a tab of the case page. */
  onTab?: (tab: CaseTab) => void;
  /** Another question that has the card for itself: "Delete this case?". */
  question?: ReactNode;
}

function CountRow({ tone, count, title, text, onOpen }: { tone: "stop" | "warn" | "good"; count: ReactNode; title: string; text: string; onOpen?: () => void }) {
  return (
    <button type="button" className={`count-row count-row-${tone}`} onClick={onOpen}>
      <span className="count-row-number">{count}</span>{" "}
      <span>{title} <small>{text}</small></span>
      <Icon name="arrow-right" size={18} />
    </button>
  );
}

export function DecisionPanel({ packet, decision, own = false, name, onTab, question = null }: PanelProps) {
  const [asking, setAsking] = useState<DecisionKind | null>(null);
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
  const stops = openHard || hardBlocks.length;
  const hardNames = hardBlocks.map((r) => ruleWords(r.rule_id)).join(", ");
  const of = name ? ` for ${name}` : "";
  const ask: Record<DecisionKind, { title: string; yes: string; danger?: boolean; text: string }> = {
    APPROVE: {
      title: `Sign and approve this loan${of}?`,
      yes: "Yes, sign and approve",
      text: `${rupeesText(packet.proposal.amount_paise)} over ${packet.proposal.tenure_months} months. This cannot be changed afterwards. It puts your name on the memo and saves a draft sanction record. No money moves.`,
    },
    REJECT: {
      title: `Reject this loan${of}?`,
      yes: "Yes, reject it",
      danger: true,
      text: "The case closes as rejected. This cannot be changed afterwards. Your reason is saved with the decision.",
    },
    SEND_BACK: {
      title: "Send this case back?",
      yes: "Yes, send it back",
      text: "It goes back for more work before anyone can decide. Your reason is saved with the decision.",
    },
  };
  // The same conditions as on the buttons: a question is never left open for something that is no longer possible.
  const possible = asking !== null && !locked && (asking === "APPROVE" ? !own && !blocked && hardBlocks.length === 0 : reasonOk);
  const box = question ?? (possible ? (
    <ConfirmBox
      key={asking}
      title={ask[asking].title}
      yes={ask[asking].yes}
      danger={ask[asking].danger}
      onNo={() => {
        flushSync(() => setAsking(null)); // the buttons are back before one can take the focus
        document.getElementById(`decide-${asking}`)?.focus();
      }}
      onYes={async () => {
        await submit(asking);
        setAsking(null);
      }}
    >
      <p>{ask[asking].text}</p>
    </ConfirmBox>
  ) : null);

  return (
    <section aria-labelledby="decision-title" className="decision-panel">
      <h2 id="decision-title">{box ? "Are you sure?" : "Your decision"}</h2>
      {box ?? (
        <>
          <div role="group" aria-label="Open objections">
            {stops > 0 && (
              <CountRow
                tone="stop"
                count={stops}
                title={`${stops === 1 ? "blocks" : "block"} the loan`}
                text={hardNames || "No answer can change that"}
                onOpen={() => onTab?.(openHard > 0 ? "objections" : "rules")}
              />
            )}
            {openOverridable > 0 && (
              <CountRow
                tone="warn"
                count={openOverridable}
                title={`${openOverridable === 1 ? "needs" : "need"} your answer`}
                text="Open Objections to answer"
                onOpen={() => onTab?.("objections")}
              />
            )}
            {stops === 0 && open.length === 0 && !blocked && (
              <CountRow tone="good" count={<Icon name="check" size={18} />} title="Nothing blocks the loan" text="No open objection" onOpen={() => onTab?.("objections")} />
            )}
          </div>

          {changes !== null && (
            <div className="error" role="alert">
              <p>
                The case changed after you opened it. Changed: {changes.length > 0 ? changes.join("; ") : "nothing visible"}.
                The latest version is shown on this page. Review it again before deciding.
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
              There is no Sign and approve button, because {hardBlocks.length === 1 ? "a hard rule" : `${hardBlocks.length} hard rules`} did not
              pass: {hardNames}. No answer can change that. Reject the case or send it back.
            </p>
          ) : blocked ? (
            <p role="status">
              {openHard > 0
                ? "Sign and approve is off: an objection that nobody can answer away is open. Reject the case or send it back."
                : openOverridable === 0
                  ? `Sign and approve is off: the server counts ${packet.blocking.open_objections} open objections. Reload the page to see them.`
                  : `Sign and approve is off until ${openOverridable === 1 ? "the open objection has" : `all ${openOverridable} open objections have`} an answer. Answer in the Objections tab.`}
            </p>
          ) : own ? null : (
            <p className="muted">Signing puts your name on the memo and creates a draft sanction record. No money moves.</p>
          )}

          {own && hardBlocks.length === 0 && (
            <p role="status" id="own-case" className="gov-own">You opened this case, so another officer has to approve it.</p>
          )}

          {error && (
            <div>
              <ErrorNotice error={error} />
              {error.code === "E-DEC-002" && (
                <p className="muted">
                  Open objections: {packet.blocking.open_objections} ({packet.blocking.open_hard} hard,{" "}
                  {packet.blocking.open_critical} critical).
                </p>
              )}
              {error.retryable && <p className="muted">You can try again; the same request will be sent.</p>}
            </div>
          )}

          {result && (
            <div className="ok" role="status">
              <p>Decision recorded: {RESULT_LABELS[result.kind]}</p>
              <p className="muted">
                Decision {result.decision_id} · case version {result.case_version}
              </p>
            </div>
          )}

          <div className="ready">
            {readyReasons(packet, objections, !own && !blocked && hardBlocks.length === 0).map(({ label, reasons }) => (
              <div key={label} role="group" aria-label={`Ready reasons: ${label}`}>
                <span aria-hidden="true">{label}</span>
                {reasons.map(([short, sentence]) => (
                  <button key={short} type="button" title={sentence} disabled={locked} onClick={() => setReason(sentence)}>{short}</button>
                ))}
              </div>
            ))}
          </div>
          <label htmlFor="decision-reason">
            Your reason (needed for Reject and Send back
            {answeredOverridable ? ", and for Approve because an objection on this case was answered" : ""}; at least {MIN_TEXT}{" "}
            characters)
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
              <button type="button" id="decide-APPROVE" className="btn-main" aria-describedby={own ? "own-case" : undefined} onClick={() => setAsking("APPROVE")} disabled={locked || blocked || own}>
                {KIND_LABELS.APPROVE}
              </button>
            )}
            <button type="button" id="decide-REJECT" className="btn-danger" onClick={() => setAsking("REJECT")} disabled={locked || !reasonOk}>
              {KIND_LABELS.REJECT}
            </button>
            <button type="button" id="decide-SEND_BACK" onClick={() => setAsking("SEND_BACK")} disabled={locked || !reasonOk}>
              {KIND_LABELS.SEND_BACK}
            </button>
          </div>

          {/* R1: the four binding values, exactly as in the packet on screen. Version and run are always in view on one
              line; the two hashes are folded under Technical details. */}
          <div className="binding" role="group" aria-label="Binding values">
            <dl className="facts binding-line">
              <dt>Case version</dt>
              <dd>{packet.case_version}</dd>
              <dt>Run</dt>
              <dd>{packet.run_no}</dd>
            </dl>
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
        </>
      )}
    </section>
  );
}
