// Decision screen (W2-RS-03). The rules are docs/architecture/web/web_design.md section 5, tagged R1..R12 below.
// The store decides every decision; this screen only shows what the officer is deciding on, collects the officer's
// words and shows the server's answer. Nothing here moves money: approval creates a draft sanction record only.
// Every document-derived string is rendered as plain text by React (R11). The officer's identity is never sent (R12).
import { useCallback, useEffect, useRef, useState } from "react";

import type { ApiClient } from "../api/client";
import type {
  DecisionRequestBody,
  DecisionView,
  ObjectionView,
  PolicyResultView,
  ReviewPacket,
} from "../api/types";
import { ErrorNotice, shortHash } from "../components/common";
import { type ApiError, toApiError } from "../errors";
import { newIdempotencyKey, SubmitOnceButton } from "../lib/idempotency";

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

const CLASS_LABELS: Record<ObjectionView["blocker_class"], string> = {
  HARD: "Hard",
  OVERRIDABLE: "Overridable",
};

const SEVERITY_LABELS: Record<string, string> = {
  CRITICAL: "Critical severity",
  HIGH: "High severity",
  MEDIUM: "Medium severity",
  LOW: "Low severity",
  INFO: "Information",
};

const STATUS_LABELS: Record<ObjectionView["status"], string> = {
  OPEN: "Open",
  CLEARED: "Answered",
  SUPERSEDED: "Superseded",
};

/** R2: class, severity and status as words; the colour of the tag is never the only signal. */
export function objectionWords(objection: ObjectionView): [string, string, string] {
  return [
    CLASS_LABELS[objection.blocker_class],
    SEVERITY_LABELS[objection.severity] ?? objection.severity,
    STATUS_LABELS[objection.status],
  ];
}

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

/**
 * R5: one idempotency key per attempt. An attempt is one request body for one action; a retry of the same body
 * (network error, timeout) reuses the key. The key is replaced after a success, after a refusal, or when the
 * officer changes what is being sent, so a changed request is never sent under an old key.
 */
function useAttemptKeys() {
  const attempts = useRef(new Map<string, { key: string; body: string }>());
  const keyFor = useCallback((scope: string, body: string): string => {
    const current = attempts.current.get(scope);
    if (current && current.body === body) return current.key;
    const key = newIdempotencyKey();
    attempts.current.set(scope, { key, body });
    return key;
  }, []);
  const finish = useCallback((scope: string) => attempts.current.delete(scope), []);
  return { keyFor, finish };
}

interface PanelProps {
  caseId: string;
  packet: ReviewPacket;
  client: DecisionClient;
  /** Called with a freshly loaded packet (after a stale refusal). */
  onPacket: (packet: ReviewPacket) => void;
  /** Called once the server has recorded a decision. */
  onDecided: (decision: DecisionView) => void;
  onEvidence: (ev: string) => void;
}

export function DecisionPanel({ caseId, packet, client, onPacket, onDecided, onEvidence }: PanelProps) {
  const attempts = useAttemptKeys();
  const [answered, setAnswered] = useState<Record<string, ObjectionView>>({});
  const [reason, setReason] = useState("");
  const [error, setError] = useState<ApiError | null>(null);
  const [changes, setChanges] = useState<string[] | null>(null);
  const [needsReview, setNeedsReview] = useState(false);
  const [result, setResult] = useState<DecisionView | null>(null);

  // A new packet replaces every local answer: the server's copy is now the truth.
  useEffect(() => setAnswered({}), [packet]);

  const objections = packet.objections.map((o) => answered[o.objection_id] ?? o);
  const hardBlocks = hardPolicyBlocks(packet);
  const answeredOverridable = objections.some(
    (o) => o.blocker_class === "OVERRIDABLE" && o.status === "CLEARED" && !!o.answer_text,
  );
  const reasonOk = reason.trim().length >= MIN_TEXT;
  const locked = needsReview || result !== null;
  // R4: the packet's flag, except when every objection on this screen has been answered here: "blocked" means an
  // OPEN rule objection (API BlockingSummary), so with none OPEN nothing can block. The answers are the server's
  // own replies, and the server still decides (E-DEC-002 or, after an answer, E-DEC-001 for the old values).
  const answeredHere = Object.keys(answered).length > 0;
  const blocked = packet.blocking.blocked && (!answeredHere || objections.some((o) => o.status === "OPEN"));

  const submit = useCallback(
    async (kind: DecisionKind) => {
      const body: DecisionRequestBody = { kind, ...bindingOf(packet), reason_text: reason.trim() };
      const key = attempts.keyFor("decision", JSON.stringify(body));
      setError(null);
      try {
        const view = await client.submitDecision(caseId, body, key);
        attempts.finish("decision");
        setResult(view);
        onDecided(view);
      } catch (err: unknown) {
        const apiError = toApiError(err);
        setError(apiError);
        if (apiError.retryable) return; // same attempt: a retry by the officer reuses the key
        attempts.finish("decision");
        if (apiError.code === "E-DEC-001") {
          // R7: reload, say what changed, ask for a fresh review; never resubmit automatically.
          try {
            const fresh = await client.getReview(caseId);
            setChanges(changedBindings(bindingOf(packet), bindingOf(fresh)));
            setNeedsReview(true);
            onPacket(fresh);
          } catch (reloadErr: unknown) {
            setError(toApiError(reloadErr));
          }
        }
      }
    },
    [attempts, caseId, client, onDecided, onPacket, packet, reason],
  );

  return (
    <section aria-labelledby="decision-title" className="card">
      <h2 id="decision-title">Decision</h2>

      <h3>Objections</h3>
      {objections.length === 0 ? (
        <p>None.</p>
      ) : (
        <ul className="list">
          {objections.map((objection) => (
            <ObjectionWithAnswer
              key={objection.objection_id}
              caseId={caseId}
              objection={objection}
              client={client}
              attempts={attempts}
              disabled={locked}
              onAnswered={(view) => setAnswered((prev) => ({ ...prev, [view.objection_id]: view }))}
              onEvidence={onEvidence}
            />
          ))}
        </ul>
      )}

      <h3>This decision will carry</h3>
      {/* R1: the four binding values, exactly as in the packet on screen */}
      <dl className="facts" aria-label="Binding values">
        <dt>Case version</dt>
        <dd>{packet.case_version}</dd>
        <dt>Run</dt>
        <dd>{packet.run_no}</dd>
        <dt>Proposal</dt>
        <dd>
          <code>{shortHash(packet.proposal_hash)}</code>
        </dd>
        <dt>Memo</dt>
        <dd>
          <code>{shortHash(packet.cam_hash)}</code>
        </dd>
      </dl>

      {changes !== null && (
        <div className="error" role="alert">
          <p>
            The case changed after you opened it. Changed: {changes.length > 0 ? changes.join("; ") : "nothing visible"}.
            The latest version is shown above. Review it again before deciding.
          </p>
          {needsReview && (
            <button type="button" onClick={() => setNeedsReview(false)}>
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
      ) : null}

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
          <SubmitOnceButton onSubmit={() => submit("APPROVE")} disabled={locked || blocked}>
            {KIND_LABELS.APPROVE}
          </SubmitOnceButton>
        )}
        <SubmitOnceButton onSubmit={() => submit("REJECT")} disabled={locked || !reasonOk}>
          {KIND_LABELS.REJECT}
        </SubmitOnceButton>
        <SubmitOnceButton onSubmit={() => submit("SEND_BACK")} disabled={locked || !reasonOk}>
          {KIND_LABELS.SEND_BACK}
        </SubmitOnceButton>
      </div>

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

interface ObjectionProps {
  caseId: string;
  objection: ObjectionView;
  client: DecisionClient;
  attempts: ReturnType<typeof useAttemptKeys>;
  disabled: boolean;
  onAnswered: (view: ObjectionView) => void;
  onEvidence: (ev: string) => void;
}

function ObjectionWithAnswer({
  caseId,
  objection,
  client,
  attempts,
  disabled,
  onAnswered,
  onEvidence,
}: ObjectionProps) {
  const [text, setText] = useState("");
  const [error, setError] = useState<ApiError | null>(null);
  const canAnswer = objection.status === "OPEN" && objection.blocker_class === "OVERRIDABLE";
  const inputId = `answer-${objection.objection_id}`;

  const answer = useCallback(async () => {
    const scope = `answer:${objection.objection_id}`;
    const key = attempts.keyFor(scope, text.trim());
    setError(null);
    try {
      const view = await client.answerObjection(caseId, objection.objection_id, text.trim(), key);
      attempts.finish(scope);
      onAnswered(view);
    } catch (err: unknown) {
      const apiError = toApiError(err);
      setError(apiError);
      if (!apiError.retryable) attempts.finish(scope);
    }
  }, [attempts, caseId, client, objection.objection_id, onAnswered, text]);

  return (
    <li>
      <ObjectionLine objection={objection} onEvidence={onEvidence} />
      {objection.blocker_class === "HARD" && objection.status === "OPEN" && (
        <p className="muted">Can only lead to reject or send back.</p>
      )}
      {canAnswer && (
        <div>
          <label htmlFor={inputId}>Answer (at least {MIN_TEXT} characters)</label>
          <textarea
            id={inputId}
            value={text}
            maxLength={2000}
            disabled={disabled}
            onChange={(event) => setText(event.target.value)}
          />
          <SubmitOnceButton onSubmit={answer} disabled={disabled || text.trim().length < MIN_TEXT}>
            Answer objection
          </SubmitOnceButton>
        </div>
      )}
      {error && <ErrorNotice error={error} />}
    </li>
  );
}

/** One objection as words, its text as plain text, its evidence chips and its answer if any. */
export function ObjectionLine({ objection, onEvidence }: { objection: ObjectionView; onEvidence: (ev: string) => void }) {
  const [klass, severity, status] = objectionWords(objection);
  return (
    <>
      <span className="tag">{klass}</span> <span className="tag">{severity}</span>{" "}
      <span className="tag">{status}</span> {objection.text}{" "}
      {objection.ev_ids.map((ev) => (
        <EvidenceChip key={ev} ev={ev} onOpen={onEvidence} />
      ))}
      {objection.answer_text ? <p className="muted">Answer: {objection.answer_text}</p> : null}
    </>
  );
}

export function EvidenceChip({ ev, onOpen }: { ev: string; onOpen: (ev: string) => void }) {
  return (
    <button type="button" className="evidence" onClick={() => onOpen(ev)} aria-label={`Open evidence ${ev}`}>
      {ev}
    </button>
  );
}
