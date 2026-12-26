// The stored memo is written before the officer answers or decides, and it never changes: its hash is what was approved.
// Only the line "Still open for the officer" is shown by what is true now, from the objections and the state of the case.
import type { CaseStatus, ObjectionView } from "../api/types";

const OPEN = /^Still open for the officer: (.+)\.$/s;
const ENDED: Partial<Record<CaseStatus, string>> = { APPROVED: "approved", REJECTED: "rejected", SENT_BACK: "sent back" };
export const MEMO_LATER = "The memo was written before the officer acted. The lines about objections show what happened since.";

/** The memo writer's words for an objection (agents/cam_writer/words.py). Unknown words count for every objection. */
const CODES: Record<string, string> = {
  "a hard policy rule did not pass": "CHK_POLICY_HARD",
  "part of the analysis is missing": "CHK_AGENT_FAILED",
  "a required figure could not be concluded": "CHK_AGENT_INCONCLUSIVE",
  "a critical finding needs attention": "CHK_CRITICAL_FINDING",
  "the file scan found something unusual": "CHK_SCAN_SIGNAL",
  "GST data is missing": "CHK_GST_MISSING",
  "a figure covers only part of the period": "CHK_MISSING_MONTHS",
  "the credit report is too old": "CHK_STALE_BUREAU",
  "a hard rule passed, close to its limit": "CHK_NEAR_LIMIT",
  "records disagree": "CHK_CONTRADICTION",
  "a row of the bank statement does not add up, so the statement can't be trusted": "CHANGED_STATEMENT",
  "the loan is limited by a rule, not by the request": "CHK_BINDING_NOT_REQUESTED",
  "a step used its backup method": "CHK_FALLBACK_USED",
  "a memo sentence had no source": "CHK_CAM_INSUFFICIENT_EVIDENCE",
};
const codeOf = (o: ObjectionView) => (o.code === "CHK_CONTRADICTION" && o.blocker_class === "HARD" ? "CHANGED_STATEMENT" : o.code);

export function memoLine(text: string, objections: readonly ObjectionView[], status: CaseStatus | undefined): string {
  const what = OPEN.exec(text)?.[1];
  if (what === undefined) return text;
  const code = CODES[what];
  const about = code === undefined ? objections : objections.filter((o) => codeOf(o) === code);
  const ended = status && ENDED[status];
  if (about.length === 0) return ended ? `Raised before the case was ${ended}: ${what}.` : text;
  if (about.some((o) => o.status === "OPEN")) return ended ? `Not answered when the case was ${ended}: ${what}.` : text;
  return about.every((o) => o.answer_text?.trim()) ? `Answered in writing by the officer: ${what}.` : `No longer open: ${what}.`;
}

/** Does any line read differently now than when the memo was written? */
export const saysMore = (lines: readonly string[], objections: readonly ObjectionView[], status: CaseStatus | undefined) =>
  lines.some((l) => memoLine(l, objections, status) !== l);
