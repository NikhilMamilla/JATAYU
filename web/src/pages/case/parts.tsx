// Small parts shared by the case tabs. Every document-derived string is rendered as plain text by React (R11).
import type { ObjectionView, PolicyResultView } from "../../api/types";
import { Chip, type ChipTone, type IconName, SourceChip } from "../../ui";
import { objectionSentence } from "../../lib/words";
import { evidenceWord } from "../EvidencePanel";

const CLASS_LABELS: Record<ObjectionView["blocker_class"], string> = {
  HARD: "Blocks the loan",
  OVERRIDABLE: "Needs an answer",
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

export function severityWords(severity: string): string {
  return SEVERITY_LABELS[severity] ?? severity;
}

/** The class badge (guide page 11): Hard is solid red, the one other place solid red is used besides the banner;
 * Overridable is amber with its triangle, as in the decision panel. */
export function ClassChip({ blockerClass }: { blockerClass: ObjectionView["blocker_class"] }) {
  return blockerClass === "HARD" ? (
    <Chip tone="solid" icon="octagon-alert">
      {CLASS_LABELS.HARD}
    </Chip>
  ) : (
    <Chip tone="warn" icon="triangle-alert">
      {CLASS_LABELS.OVERRIDABLE}
    </Chip>
  );
}

/** One objection as a card (guide page 12): type, severity and status, the code small; its sentence as plain text;
 * its sources; its answer if any. */
export function ObjectionLine({
  objection,
  onEvidence,
  rules,
}: {
  objection: ObjectionView;
  onEvidence: (evIds: string[]) => void;
  /** The policy results, so a rule that could not be checked is not said to have failed. */
  rules?: readonly PolicyResultView[];
}) {
  const [, severity, status] = objectionWords(objection);
  return (
    <>
      <p className="objection-head">
        <ClassChip blockerClass={objection.blocker_class} />{" "}
        <span className="objection-meta">
          {severity} · {status}
        </span>{" "}
        <code className="objection-code">{objection.code}</code>
      </p>
      <p className="objection-text">{objectionSentence(objection.text, rules)}</p>
      {objection.ev_ids.length > 0 && (
        <SourceChip evIds={objection.ev_ids} noun={evidenceWord(objection.ev_ids)} onOpen={onEvidence} />
      )}
      {objection.answer_text ? <p className="muted objection-answer">Answer: {objection.answer_text}</p> : null}
    </>
  );
}

const RESULT: Record<PolicyResultView["outcome"], [string, ChipTone, IconName]> = {
  PASS: ["Passed", "pass", "check"],
  FAIL: ["Failed", "stop", "x"],
  UNKNOWN: ["Not checked", "warn", "circle-help"],
};

/** A policy result as a chip with an icon and a word (guide page 11). */
export function ResultChip({ outcome }: { outcome: PolicyResultView["outcome"] }) {
  const [word, tone, icon] = RESULT[outcome];
  return (
    <Chip tone={tone} icon={icon}>
      {word}
    </Chip>
  );
}
