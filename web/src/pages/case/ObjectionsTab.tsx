// Objections tab (UI guide v2, pages 12, 17 and 19). Hard first. Objections of the same class and code are one card
// ("10 of these") that opens to the single ones; each single objection keeps its own answer box and button, so there
// is never one answer for many. A hard objection has no answer box. While a decision can be made the tab gets the
// object useDecision returns (the decision panel gets the same one), so an answer typed here is kept when the officer
// switches tabs or closes a group. Otherwise it lists the objections only.
import { useState } from "react";

import type { ObjectionView, PolicyResultView } from "../../api/types";
import { ErrorNotice } from "../../components/common";
import { SubmitOnceButton } from "../../lib/idempotency";
import { checkWords } from "../../lib/words";
import { SourceChip } from "../../ui";
import { MIN_TEXT } from "../DecisionPanel";
import { evidenceWord } from "../EvidencePanel";
import type { Decision } from "../useDecision";
import { ClassChip, ObjectionLine, severityWords } from "./parts";
import type { CaseTabProps } from "./types";

const CLASS_ORDER: ObjectionView["blocker_class"][] = ["HARD", "OVERRIDABLE"];
const SEVERITY_ORDER = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"];

const rank = (list: readonly string[], value: string) => (list.includes(value) ? list.indexOf(value) : list.length);

export interface ObjectionGroup {
  key: string;
  items: ObjectionView[];
}

/** Hard first, then by severity, otherwise the server's order; objections of the same class and code together. */
export function groupObjections(objections: readonly ObjectionView[]): ObjectionGroup[] {
  const groups = new Map<string, ObjectionGroup & { first: number }>();
  objections.forEach((o, i) => {
    const key = `${o.blocker_class}|${o.code}`;
    const group = groups.get(key);
    if (group) group.items.push(o);
    else groups.set(key, { key, items: [o], first: i });
  });
  const worst = (g: ObjectionGroup) => Math.min(...g.items.map((o) => rank(SEVERITY_ORDER, o.severity)));
  return [...groups.values()]
    .sort((a, b) => {
      const [x, y] = [a.items[0], b.items[0]];
      if (!x || !y) return 0;
      return (
        rank(CLASS_ORDER, x.blocker_class) - rank(CLASS_ORDER, y.blocker_class) ||
        worst(a) - worst(b) ||
        a.first - b.first
      );
    })
    .map(({ key, items }) => ({ key, items }));
}

export function ObjectionsTab({ packet, onEvidence, decision }: CaseTabProps & { decision: Decision | null }) {
  const objections = decision ? decision.objections : packet.objections;
  return (
    <>
      <h2>Objections</h2>
      {objections.length === 0 ? (
        <p>None.</p>
      ) : (
        <ul className="list objections">
          {groupObjections(objections).map((group) =>
            group.items.length === 1 && group.items[0] ? (
              <Single key={group.key} objection={group.items[0]} decision={decision} onEvidence={onEvidence} rules={packet.policy_results} />
            ) : (
              <Group key={group.key} items={group.items} decision={decision} onEvidence={onEvidence} rules={packet.policy_results} />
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

function Single({
  objection,
  decision,
  onEvidence,
  rules,
}: {
  objection: ObjectionView;
  decision: Decision | null;
  onEvidence: (evIds: string[]) => void;
  rules?: readonly PolicyResultView[];
}) {
  return decision ? (
    <ObjectionWithAnswer objection={objection} decision={decision} onEvidence={onEvidence} rules={rules} />
  ) : (
    <ObjectionItem objection={objection} onEvidence={onEvidence} rules={rules} />
  );
}

/** Several objections with the same class and code: one card that opens to the single ones, each with its own answer. */
function Group({
  items,
  decision,
  onEvidence,
  rules,
}: {
  items: ObjectionView[];
  decision: Decision | null;
  onEvidence: (evIds: string[]) => void;
  rules?: readonly PolicyResultView[];
}) {
  const [open, setOpen] = useState(false);
  const first = items[0];
  if (!first) return null;
  const worst = [...items].sort((a, b) => rank(SEVERITY_ORDER, a.severity) - rank(SEVERITY_ORDER, b.severity))[0] ?? first;
  const openNow = items.filter((o) => o.status === "OPEN").length;
  const evIds = [...new Set(items.flatMap((o) => o.ev_ids))];
  const listId = `objections-${first.blocker_class}-${first.code}`.replace(/[^A-Za-z0-9_-]/g, "-");
  return (
    <li className="objection-group">
      <p className="objection-head">
        <ClassChip blockerClass={first.blocker_class} />{" "}
        <span className="objection-meta">
          {severityWords(worst.severity)} · {items.length} of these · {openNow} open
        </span>{" "}
        <code className="objection-code">{first.code}</code>
      </p>
      <p className="objection-text">{checkWords(first.code, first.blocker_class)}</p>
      <p className="objection-actions">
        {evIds.length > 0 && <SourceChip evIds={evIds} noun={evidenceWord(evIds)} onOpen={onEvidence} />}
        <button type="button" aria-expanded={open} aria-controls={listId} onClick={() => setOpen((v) => !v)}>
          {open ? "Hide them" : `See all ${items.length}`}
        </button>
      </p>
      {open && (
        <ul className="list" id={listId}>
          {items.map((o) => (
            <Single key={o.objection_id} objection={o} decision={decision} onEvidence={onEvidence} rules={rules} />
          ))}
        </ul>
      )}
    </li>
  );
}

export function ObjectionItem({
  objection,
  onEvidence,
  rules,
}: {
  objection: ObjectionView;
  onEvidence: (evIds: string[]) => void;
  rules?: readonly PolicyResultView[];
}) {
  return (
    <li className="objection">
      <ObjectionLine objection={objection} onEvidence={onEvidence} rules={rules} />
    </li>
  );
}

function ObjectionWithAnswer({
  objection,
  decision,
  onEvidence,
  rules,
}: {
  objection: ObjectionView;
  decision: Decision;
  onEvidence: (evIds: string[]) => void;
  rules?: readonly PolicyResultView[];
}) {
  const id = objection.objection_id;
  const text = decision.drafts[id] ?? "";
  const error = decision.answerErrors[id] ?? null;
  const canAnswer = objection.status === "OPEN" && objection.blocker_class === "OVERRIDABLE";
  const inputId = `answer-${id}`;
  return (
    <li className="objection">
      <ObjectionLine objection={objection} onEvidence={onEvidence} rules={rules} />
      {objection.blocker_class === "HARD" && objection.status === "OPEN" && (
        <p className="muted objection-hard">Can only lead to reject or send back.</p>
      )}
      {canAnswer && (
        <div className="objection-answer-box">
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
