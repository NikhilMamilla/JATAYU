// Small parts shared by the case tabs. Every document-derived string is rendered as plain text by React (R11).
import type { ObjectionView } from "../../api/types";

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

/** One objection as words, its text as plain text, its evidence chips and its answer if any. */
export function ObjectionLine({
  objection,
  onEvidence,
}: {
  objection: ObjectionView;
  onEvidence: (evIds: string[]) => void;
}) {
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

/** One evidence id; a click hands the page a list with that one id. */
export function EvidenceChip({ ev, onOpen }: { ev: string; onOpen: (evIds: string[]) => void }) {
  return (
    <button type="button" className="evidence" onClick={() => onOpen([ev])} aria-label={`Open evidence ${ev}`}>
      {ev}
    </button>
  );
}
