// "Grade on hold" (R1): one rule, and every screen that shows a grade for an undecided case says the same thing.
import { cleanup, render, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { CaseDetail, CaseStatus, ObjectionView, ReviewPacket } from "../api/types";
import { DecisionBanner } from "../pages/case/DecisionBanner";
import { rowsOf } from "../pages/ComparePage";
import { Paper } from "../pages/memo/PrintMemo";
import type { Decision } from "../pages/useDecision";
import { GRADE_IS_NOT_APPROVAL, gradeOnHold, gradeShown, gradeText, HOLD_WORD, holdLine } from "./gradeHold";

const PASS = { rule_id: "POL-DSCR-001", rule_kind: "HARD", outcome: "PASS", observed_text: "1.4431", threshold_text: ">= 1.25", ev_ids: [] };
const objection = (over: Partial<ObjectionView> = {}) =>
  ({ objection_id: "O1", code: "X", severity: "HIGH", blocker_class: "HARD", status: "OPEN", owner_agent: "fraud", text: "Money goes round in a circle.", ev_ids: [], answer_text: null, ...over }) as unknown as ObjectionView;

function packet(over: Partial<ReviewPacket> = {}): ReviewPacket {
  return {
    case_id: "C1", status: "AWAITING_APPROVAL", case_version: 3, run_no: 1, proposal_hash: "a".repeat(64), cam_hash: "b".repeat(64),
    proposal: { proposal_id: "P", proposal_hash: "a".repeat(64), amount_paise: 20_00_000_00, tenure_months: 36, emi_paise: 65_477_44, rate_bp: 1100, risk_grade: "A", binding_constraint: "REQUESTED", scenarios: [] },
    cam: { cam_version_no: 1, cam_hash: "b".repeat(64), deleted_count: 0, limitations: [], sentences: [] },
    objections: [],
    policy_results: [PASS],
    metrics: [{ code: "DSCR_PROFORMA", value_text: "1.4431", unit: "RATIO", status: "OK", ev_ids: [] }],
    findings: [],
    blocking: { blocked: false, open_objections: 0, open_hard: 0, open_critical: 0, reasons: [] },
    synthetic: true,
    ...over,
  } as unknown as ReviewPacket;
}
const detail = (status: CaseStatus = "AWAITING_APPROVAL") =>
  ({ case_id: "C1", applicant_label: "Meruva Textiles", status, requested_amount_paise: 20_00_000_00, case_version: 3, status_history: [], last_decision: null }) as unknown as CaseDetail;

const openHard = () => packet({ objections: [objection()], blocking: { blocked: true, open_objections: 1, open_hard: 1, open_critical: 0, reasons: [] } as never });
const failedRule = (outcome: "FAIL" | "UNKNOWN" = "FAIL") => packet({ policy_results: [{ ...PASS, outcome }] as never });
const softOnly = () =>
  packet({ objections: [objection({ blocker_class: "OVERRIDABLE" })], blocking: { blocked: true, open_objections: 1, open_hard: 0, open_critical: 0, reasons: [] } as never });

afterEach(cleanup);

describe("gradeOnHold", () => {
  it("holds a real grade when a hard objection is open", () => {
    expect(gradeOnHold(openHard(), "AWAITING_APPROVAL")).toBe(true);
  });
  it("holds it when a hard rule failed or could not be checked", () => {
    expect(gradeOnHold(failedRule("FAIL"), "AWAITING_APPROVAL")).toBe(true);
    expect(gradeOnHold(failedRule("UNKNOWN"), "AWAITING_APPROVAL")).toBe(true);
  });
  it("does not hold it for soft objections only, or when nothing is wrong", () => {
    expect(gradeOnHold(softOnly(), "AWAITING_APPROVAL")).toBe(false);
    expect(gradeOnHold(packet(), "AWAITING_APPROVAL")).toBe(false);
  });
  it("a soft rule that failed does not hold it", () => {
    expect(gradeOnHold(packet({ policy_results: [{ ...PASS, rule_kind: "SOFT", outcome: "FAIL" }] as never }), "AWAITING_APPROVAL")).toBe(false);
  });
  it("INCONCLUSIVE stays Not graded, never On hold", () => {
    const p = failedRule();
    p.proposal.risk_grade = "INCONCLUSIVE" as never;
    expect(gradeShown(p, "AWAITING_APPROVAL")).toEqual({ kind: "none" });
    expect(gradeText(gradeShown(p, "AWAITING_APPROVAL"))).toBe("Not graded");
  });
  it("a decided case shows its calculated grade as it is", () => {
    for (const status of ["APPROVED", "REJECTED", "SENT_BACK"] as const) {
      expect(gradeShown(openHard(), status)).toEqual({ kind: "grade", grade: "A" });
    }
  });
  it("follows the objections on screen: an answered hard objection no longer holds", () => {
    const p = openHard();
    expect(gradeOnHold(p, "AWAITING_APPROVAL", [objection({ status: "CLEARED" })])).toBe(false);
    expect(gradeOnHold(p, "AWAITING_APPROVAL", p.objections)).toBe(true);
  });
  it("keeps the calculated grade in the data and in the words", () => {
    const p = openHard();
    expect(gradeShown(p, "AWAITING_APPROVAL")).toEqual({ kind: "hold", grade: "A" });
    expect(p.proposal.risk_grade).toBe("A");
    expect(holdLine("A")).toBe("Calculated grade A. Unresolved serious findings.");
  });
});

function decisionFor(p: ReviewPacket): Decision {
  const hardBlocks = p.policy_results.filter((r) => r.rule_kind === "HARD" && r.outcome !== "PASS");
  return { objections: p.objections, hardBlocks, blocked: p.blocking.blocked } as unknown as Decision;
}
function banner(p: ReviewPacket, status: CaseStatus = "AWAITING_APPROVAL") {
  const d = detail(status);
  const canDecide = status === "AWAITING_APPROVAL";
  return render(<DecisionBanner packet={p} detail={d} onEvidence={() => undefined} decision={decisionFor(p)} canDecide={canDecide} />).container;
}
const gradeCell = (root: HTMLElement) => within(root).getByText("Risk grade").parentElement!;
const compareGrade = (p: ReviewPacket, status: CaseStatus = "AWAITING_APPROVAL") =>
  rowsOf({ detail: detail(status), packet: p } as never)[0]![1].find(([name]) => name === "Risk grade")![1];
function memoGrade(p: ReviewPacket, status: CaseStatus = "AWAITING_APPROVAL") {
  const root = render(<Paper data={{ detail: detail(status), packet: p, risk: null, sources: new Map(), printedAt: "2026-12-28T08:00:00Z" }} />).container;
  const term = [...root.querySelectorAll("dt")].find((dt) => dt.textContent === "Risk grade")!;
  return term.nextElementSibling!.textContent;
}

describe("every screen says the same", () => {
  it("the banner says On hold large, with the calculated grade and the line that keeps the ideas apart", () => {
    const root = banner(openHard());
    const cell = gradeCell(root);
    const big = within(cell).getByText(HOLD_WORD);
    expect(big.classList.contains("res-hold")).toBe(true);
    expect(cell.textContent).toContain("Calculated grade A. Unresolved serious findings.");
    expect(within(cell).queryByText("A")).toBeNull(); // no big letter A
    expect(root.textContent).toContain(GRADE_IS_NOT_APPROVAL);
  });
  it("the banner, the printed memo and the compare page agree", () => {
    for (const p of [openHard(), failedRule(), failedRule("UNKNOWN")]) {
      expect(gradeCell(banner(p)).textContent).toContain(HOLD_WORD);
      expect(memoGrade(p)).toBe("On hold. Calculated grade A. Unresolved serious findings.");
      expect(compareGrade(p)).toBe("On hold. Calculated grade A. Unresolved serious findings.");
      cleanup();
    }
  });
  it("soft objections only: the grade is shown as before, everywhere", () => {
    const p = softOnly();
    const cell = gradeCell(banner(p));
    expect(within(cell).getByText("A").classList.contains("banner-grade")).toBe(true);
    expect(cell.textContent).not.toContain(HOLD_WORD);
    expect(memoGrade(p)).toBe("A");
    expect(compareGrade(p)).toBe("A");
  });
  it("INCONCLUSIVE reads Not graded everywhere", () => {
    const p = failedRule();
    p.proposal.risk_grade = "INCONCLUSIVE" as never;
    expect(gradeCell(banner(p)).textContent).toContain("Not graded");
    expect(memoGrade(p)).toBe("Not graded");
    expect(compareGrade(p)).toBe("Not graded");
  });
  it("a decided case reads its grade, with no hold, everywhere", () => {
    const p = openHard();
    const cell = gradeCell(banner(p, "REJECTED"));
    expect(within(cell).getByText("A")).toBeTruthy();
    expect(cell.textContent).not.toContain(HOLD_WORD);
    expect(memoGrade(p, "REJECTED")).toBe("A");
    expect(compareGrade(p, "REJECTED")).toBe("A");
  });
});
