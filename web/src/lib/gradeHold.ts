// "Grade on hold": a case with serious problems must not show a big letter A as if it were the answer.
// The grade is the server's and is never changed here; only how it is shown. It is on hold when it is a real grade
// AND the case is not decided yet AND a HARD objection is open, or a HARD rule did not pass or could not be checked.
// The same rule the server uses to refuse an approval (E-DEC-002 / E-DEC-006); the server still decides.
import type { CaseStatus, ObjectionView, ReviewPacket } from "../api/types";

export const HOLD_WORD = "On hold";
export const NOT_GRADED = "Not graded";
/** One line that keeps the two ideas apart. */
export const GRADE_IS_NOT_APPROVAL =
  "The grade is about the money figures. Whether the case can be approved depends on the findings.";

const DECIDED: ReadonlySet<CaseStatus> = new Set<CaseStatus>(["APPROVED", "REJECTED", "SENT_BACK"]);

type GradePacket = Pick<ReviewPacket, "proposal" | "policy_results" | "objections" | "blocking">;

export type GradeShown =
  | { kind: "none" }
  | { kind: "grade"; grade: string }
  | { kind: "hold"; grade: string };

/**
 * Is the grade on hold? `objections` is the list on screen (with answers given there); without it the packet's own
 * list and its count of open hard objections are used.
 */
export function gradeOnHold(packet: GradePacket, status: CaseStatus, objections?: readonly ObjectionView[]): boolean {
  if (packet.proposal.risk_grade === "INCONCLUSIVE" || DECIDED.has(status)) return false;
  const hardRule = packet.policy_results.some((r) => r.rule_kind === "HARD" && r.outcome !== "PASS");
  const list = objections ?? packet.objections;
  const hardObjection =
    list.some((o) => o.status === "OPEN" && o.blocker_class === "HARD") ||
    (objections === undefined && (packet.blocking.open_hard ?? 0) > 0);
  return hardRule || hardObjection;
}

/** What to show for the grade: nothing graded, the grade, or the grade on hold. */
export function gradeShown(packet: GradePacket, status: CaseStatus, objections?: readonly ObjectionView[]): GradeShown {
  const grade = String(packet.proposal.risk_grade);
  if (grade === "INCONCLUSIVE") return { kind: "none" };
  return gradeOnHold(packet, status, objections) ? { kind: "hold", grade } : { kind: "grade", grade };
}

/** The line under "On hold". */
export function holdLine(grade: string): string {
  return `Calculated grade ${grade}. Unresolved serious findings.`;
}

/** The grade in one line of text, for a table or a paper: "On hold. Calculated grade A. ...", "A" or "Not graded". */
export function gradeText(shown: GradeShown): string {
  if (shown.kind === "none") return NOT_GRADED;
  if (shown.kind === "hold") return `${HOLD_WORD}. ${holdLine(shown.grade)}`;
  return shown.grade;
}
