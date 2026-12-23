// Objections tab. While a decision can be made it gets the object useDecision returns (the decision panel gets the
// same one), so an answer typed here is kept when the officer switches tabs. Otherwise it lists the objections only.
import type { ObjectionView } from "../../api/types";
import { ErrorNotice } from "../../components/common";
import { SubmitOnceButton } from "../../lib/idempotency";
import { MIN_TEXT } from "../DecisionPanel";
import type { Decision } from "../useDecision";
import { ObjectionLine } from "./parts";
import type { CaseTabProps } from "./types";

export function ObjectionsTab({ packet, onEvidence, decision }: CaseTabProps & { decision: Decision | null }) {
  const objections = decision ? decision.objections : packet.objections;
  return (
    <>
      <h2>Objections</h2>
      {objections.length === 0 ? (
        <p>None.</p>
      ) : (
        <ul className="list">
          {objections.map((objection) =>
            decision ? (
              <ObjectionWithAnswer
                key={objection.objection_id}
                objection={objection}
                decision={decision}
                onEvidence={onEvidence}
              />
            ) : (
              <ObjectionItem key={objection.objection_id} objection={objection} onEvidence={onEvidence} />
            ),
          )}
        </ul>
      )}
    </>
  );
}

/** The number shown on the tab: objections still open on this screen. */
export function openCount(objections: readonly ObjectionView[]): number {
  return objections.filter((o) => o.status === "OPEN").length;
}

export function ObjectionItem({
  objection,
  onEvidence,
}: {
  objection: ObjectionView;
  onEvidence: (evIds: string[]) => void;
}) {
  return (
    <li>
      <ObjectionLine objection={objection} onEvidence={onEvidence} />
    </li>
  );
}

function ObjectionWithAnswer({
  objection,
  decision,
  onEvidence,
}: {
  objection: ObjectionView;
  decision: Decision;
  onEvidence: (evIds: string[]) => void;
}) {
  const id = objection.objection_id;
  const text = decision.drafts[id] ?? "";
  const error = decision.answerErrors[id] ?? null;
  const canAnswer = objection.status === "OPEN" && objection.blocker_class === "OVERRIDABLE";
  const inputId = `answer-${id}`;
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
            disabled={decision.locked}
            onChange={(event) => decision.setDraft(id, event.target.value)}
          />
          <SubmitOnceButton
            onSubmit={() => decision.answer(id)}
            disabled={decision.locked || text.trim().length < MIN_TEXT}
          >
            Answer objection
          </SubmitOnceButton>
        </div>
      )}
      {error && <ErrorNotice error={error} />}
    </li>
  );
}
