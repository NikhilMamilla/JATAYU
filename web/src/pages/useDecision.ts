// State and server calls of the decision screen, moved out of DecisionPanel so the Objections tab and the decision
// panel share one copy. Called once, in CaseDetailPage. The rules are docs/architecture/web/web_design.md section 5
// (R1..R12) and do not change here: the store decides every decision; this hook only collects the officer's words,
// sends them with one idempotency key per attempt (R5) and keeps the server's answer.
import { useCallback, useEffect, useRef, useState } from "react";

import type { DecisionRequestBody, DecisionView, ObjectionView, PolicyResultView, ReviewPacket } from "../api/types";
import { type ApiError, toApiError } from "../errors";
import { newIdempotencyKey } from "../lib/idempotency";
import {
  bindingOf,
  changedBindings,
  type DecisionClient,
  type DecisionKind,
  hardPolicyBlocks,
  MIN_TEXT,
} from "./DecisionPanel";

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
  const clear = useCallback(() => attempts.current.clear(), []);
  return { keyFor, finish, clear };
}

export interface UseDecisionArgs {
  caseId: string;
  /** The packet on screen; null while there is none (no decision can be made then). */
  packet: ReviewPacket | null;
  client: DecisionClient;
  /** Called with a freshly loaded packet (after a stale refusal). */
  onPacket: (packet: ReviewPacket) => void;
  /** Called once the server has recorded a decision. */
  onDecided: (decision: DecisionView) => void;
  /** Changes at every load of the case. A new value starts a clean screen, as a newly mounted panel did. */
  resetKey: string;
}

export interface Decision {
  /** The packet's objections, with the server's reply in place of each one answered on this screen. */
  objections: ObjectionView[];
  hardBlocks: PolicyResultView[];
  blocked: boolean;
  locked: boolean;
  answeredOverridable: boolean;
  reason: string;
  setReason: (reason: string) => void;
  reasonOk: boolean;
  error: ApiError | null;
  changes: string[] | null;
  needsReview: boolean;
  confirmReviewed: () => void;
  result: DecisionView | null;
  submit: (kind: DecisionKind) => Promise<void>;
  /** Half-typed objection answers, by objection id. */
  drafts: Record<string, string>;
  setDraft: (objectionId: string, text: string) => void;
  answer: (objectionId: string) => Promise<void>;
  answerErrors: Record<string, ApiError | null>;
}

export function useDecision({ caseId, packet, client, onPacket, onDecided, resetKey }: UseDecisionArgs): Decision {
  const attempts = useAttemptKeys();
  const { clear } = attempts;
  const [answered, setAnswered] = useState<Record<string, ObjectionView>>({});
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [answerErrors, setAnswerErrors] = useState<Record<string, ApiError | null>>({});
  const [reason, setReason] = useState("");
  const [error, setError] = useState<ApiError | null>(null);
  const [changes, setChanges] = useState<string[] | null>(null);
  const [needsReview, setNeedsReview] = useState(false);
  const [result, setResult] = useState<DecisionView | null>(null);

  // Each load of the case starts clean, exactly as the panel did when it was mounted again after a reload.
  useEffect(() => {
    clear();
    setAnswered({});
    setDrafts({});
    setAnswerErrors({});
    setReason("");
    setError(null);
    setChanges(null);
    setNeedsReview(false);
    setResult(null);
  }, [resetKey, clear]);

  // A new packet replaces every local answer: the server's copy is now the truth.
  useEffect(() => setAnswered({}), [packet]);

  const objections = packet ? packet.objections.map((o) => answered[o.objection_id] ?? o) : [];
  const hardBlocks = packet ? hardPolicyBlocks(packet) : [];
  const answeredOverridable = objections.some(
    (o) => o.blocker_class === "OVERRIDABLE" && o.status === "CLEARED" && !!o.answer_text,
  );
  const reasonOk = reason.trim().length >= MIN_TEXT;
  const locked = needsReview || result !== null;
  // R4: the packet's flag, except when every objection on this screen has been answered here: "blocked" means an
  // OPEN rule objection (API BlockingSummary), so with none OPEN nothing can block. The answers are the server's
  // own replies, and the server still decides (E-DEC-002 or, after an answer, E-DEC-001 for the old values).
  const answeredHere = Object.keys(answered).length > 0;
  const blocked =
    packet !== null && packet.blocking.blocked && (!answeredHere || objections.some((o) => o.status === "OPEN"));

  const submit = useCallback(
    async (kind: DecisionKind) => {
      if (packet === null) return;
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

  const setDraft = useCallback(
    (objectionId: string, text: string) => setDrafts((prev) => ({ ...prev, [objectionId]: text })),
    [],
  );

  const answer = useCallback(
    async (objectionId: string) => {
      const text = (drafts[objectionId] ?? "").trim();
      const scope = `answer:${objectionId}`;
      const key = attempts.keyFor(scope, text);
      setAnswerErrors((prev) => ({ ...prev, [objectionId]: null }));
      try {
        const view = await client.answerObjection(caseId, objectionId, text, key);
        attempts.finish(scope);
        setAnswered((prev) => ({ ...prev, [view.objection_id]: view }));
      } catch (err: unknown) {
        const apiError = toApiError(err);
        setAnswerErrors((prev) => ({ ...prev, [objectionId]: apiError }));
        if (!apiError.retryable) attempts.finish(scope);
      }
    },
    [attempts, caseId, client, drafts],
  );

  return {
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
    confirmReviewed: () => setNeedsReview(false),
    result,
    submit,
    drafts,
    setDraft,
    answer,
    answerErrors,
  };
}
