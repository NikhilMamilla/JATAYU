// Decision banner and the part 2 case screens (UI guide v2 pages 15 to 17).
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { CaseDetail, ReviewPacket } from "../../api/types";
import styles from "../../styles/case.css?raw";
import { DecisionPanel } from "../DecisionPanel";
import type { Decision } from "../useDecision";
import {
  bannerWord,
  coverAfterLoan,
  DecisionBanner,
  type MetricView,
  openObjectionWords,
  twoDecimalsDown,
} from "./DecisionBanner";
import { StatusHistory } from "./HistoryTab";

const metric = (code: string, value_text: string | null): MetricView =>
  ({ code, value_text, unit: "RATIO", status: value_text === null ? "INCONCLUSIVE" : "OK", ev_ids: [] }) as MetricView;

const hardFail = [{ rule_id: "POL-FRD-001" }] as unknown as Decision["hardBlocks"];

function packet(over: Partial<ReviewPacket> = {}): ReviewPacket {
  return {
    case_id: "CASE-A001",
    case_version: 4,
    run_no: 1,
    status: "AWAITING_APPROVAL",
    proposal_hash: "a".repeat(64),
    cam_hash: "b".repeat(64),
    proposal: { amount_paise: 200_000_000, tenure_months: 36, emi_paise: 6_547_744, risk_grade: "A" },
    blocking: { blocked: false, open_objections: 0, open_hard: 0, open_critical: 0, reasons: [] },
    metrics: [metric("DSCR", "3.3300"), metric("DSCR_PROFORMA", "1.4400")],
    objections: [],
    policy_results: [],
    cam: { sentences: [], limitations: [], deleted_count: 0 },
    ...over,
  } as unknown as ReviewPacket;
}

const detail = (over: Partial<CaseDetail> = {}) =>
  ({
    case_id: "CASE-A001",
    applicant_label: "SYNTHETIC A",
    requested_amount_paise: 200_000_000,
    status: "AWAITING_APPROVAL",
    case_version: 4,
    status_history: [],
    ...over,
  }) as unknown as CaseDetail;

function decision(over: Partial<Decision> = {}): Decision {
  return {
    objections: [],
    hardBlocks: [],
    blocked: false,
    locked: false,
    answeredOverridable: false,
    reason: "",
    setReason: () => undefined,
    reasonOk: false,
    error: null,
    changes: null,
    needsReview: false,
    confirmReviewed: () => undefined,
    result: null,
    submit: async () => undefined,
    drafts: {},
    setDraft: () => undefined,
    answer: async () => undefined,
    answerErrors: {},
    ...over,
  };
}

describe("banner word", () => {
  it("says Blocked for a failed hard rule or a blocking objection, Can be approved only when nothing blocks", () => {
    expect(bannerWord(true, { hardBlocks: hardFail, blocked: false }, "AWAITING_APPROVAL").word).toBe("Blocked");
    expect(bannerWord(true, { hardBlocks: [], blocked: true }, "AWAITING_APPROVAL").word).toBe("Blocked");
    expect(bannerWord(true, { hardBlocks: [], blocked: false }, "AWAITING_APPROVAL")).toMatchObject({
      word: "Can be approved",
      tone: "pass",
    });
  });

  it("shows the case status in words when no decision is possible", () => {
    expect(bannerWord(true, { hardBlocks: [], blocked: false }, "AWAITING_APPROVAL", true, true).line).toBe("No open blocking objections. Another officer has to approve it.");
    expect(bannerWord(false, { hardBlocks: [], blocked: false }, "REJECTED").word).toBe("Rejected");
    expect(bannerWord(false, { hardBlocks: hardFail, blocked: true }, "INTERRUPTED").word).toBe("Interrupted");
    expect(bannerWord(false, { hardBlocks: [], blocked: false }, "APPROVED").word).toBe("Approved for sanction (draft)");
  });
});

describe("cover after loan", () => {
  it("is DSCR_PROFORMA only, never DSCR, and a dash when missing", () => {
    expect(coverAfterLoan([metric("DSCR", "3.3300"), metric("DSCR_PROFORMA", "1.4400")])).toBe("1.44×");
    expect(coverAfterLoan([metric("DSCR", "3.3300")])).toBeNull();
    expect(coverAfterLoan([metric("DSCR_PROFORMA", null)])).toBeNull();
    expect(coverAfterLoan([metric("DSCR_PROFORMA", "1.3188")])).toBe("1.31×"); // 2 decimals, rounded down
  });

  it("renders the key facts with no score; a missing cover is a dash", () => {
    const { container, rerender } = render(
      <DecisionBanner packet={packet()} detail={detail()} onEvidence={() => undefined} decision={decision()} canDecide />,
    );
    expect(container.textContent).toContain("Can be approved");
    expect(container.textContent).toContain("1.44×");
    expect(container.textContent).not.toContain("3.33");
    expect(container.textContent).not.toMatch(/score/i);
    expect(screen.queryByText("Proposed")).toBeNull();
    rerender(
      <DecisionBanner
        packet={packet({ metrics: [metric("DSCR", "3.3300")] })}
        detail={detail({ requested_amount_paise: 250_000_000 })}
        onEvidence={() => undefined}
        decision={decision({ hardBlocks: hardFail })}
        canDecide
      />,
    );
    expect(container.textContent).toContain("Blocked");
    expect(within(container).getByText("Cover after this loan").nextElementSibling?.textContent).toBe("—");
    // the proposed amount differs from the amount asked for: both are shown
    expect(container.textContent).toContain("₹25,00,000");
    expect(container.textContent).toContain("₹20,00,000");
    expect(screen.getByText("Proposed")).toBeTruthy();
  });
});

describe("banner when the analysis could not conclude", () => {
  const blockedNone = () =>
    packet({
      proposal: {
        amount_paise: 0,
        tenure_months: 36,
        emi_paise: 0,
        risk_grade: "INCONCLUSIVE",
        binding_constraint: "NONE_FEASIBLE",
      } as unknown as ReviewPacket["proposal"],
      metrics: [],
    });

  it("says Not graded in normal text size instead of INCONCLUSIVE", () => {
    const { container } = render(
      <DecisionBanner packet={blockedNone()} detail={detail()} onEvidence={() => undefined} decision={decision({ hardBlocks: hardFail })} canDecide />,
    );
    const grade = within(container).getByText("Risk grade").nextElementSibling!;
    expect(grade.textContent).toBe("Not graded");
    expect(grade.classList.contains("banner-grade-none")).toBe(true);
    expect(container.textContent).not.toContain("INCONCLUSIVE");
    const rule = styles.split("\n").find((line) => line.startsWith(".banner-grade-none")) ?? "";
    expect(rule).toContain("15px"); // body text size, not the 34px grade letter
  });

  it("shows a dash for Proposed and EMI when no loan fits, never Rs 0.00", () => {
    const { container } = render(
      <DecisionBanner packet={blockedNone()} detail={detail()} onEvidence={() => undefined} decision={decision({ hardBlocks: hardFail })} canDecide />,
    );
    expect(within(container).getByText("Proposed").nextElementSibling?.textContent).toBe("—");
    expect(within(container).getByText("EMI").nextElementSibling?.textContent).toBe("—");
    expect(container.textContent).not.toContain("₹0.00");
    expect(container.textContent).not.toContain("36 months"); // no tenure for a loan that does not exist
    expect(container.textContent).toContain("₹20,00,000"); // the amount asked for stays
    expect(container.textContent).toContain("Blocked");
  });

  it("keeps a real grade and real amounts as they are", () => {
    const { container } = render(
      <DecisionBanner packet={packet()} detail={detail()} onEvidence={() => undefined} decision={decision()} canDecide />,
    );
    expect(within(container).getByText("Risk grade").nextElementSibling?.textContent).toBe("A");
    expect(within(container).getByText("EMI").nextElementSibling?.textContent).toBe("₹65,477.44");
  });
});

describe("decision panel", () => {
  it("is titled Your decision, counts open objections by class, and folds the hashes", () => {
    const objections = [
      { objection_id: "O1", blocker_class: "HARD", status: "OPEN" },
      { objection_id: "O2", blocker_class: "OVERRIDABLE", status: "OPEN" },
      { objection_id: "O3", blocker_class: "OVERRIDABLE", status: "CLEARED" },
    ] as unknown as Decision["objections"];
    const { container } = render(<DecisionPanel packet={packet()} decision={decision({ objections })} />);
    expect(screen.getByRole("heading", { name: "Your decision" }).id).toBe("decision-title");
    const rows = within(screen.getByRole("group", { name: "Open objections" })).getAllByRole("button");
    expect(rows.map((r) => r.textContent)).toEqual(["1 blocks the loan No answer can change that", "1 needs your answer Open Objections to answer"]);
    const tech = container.querySelector("details.tech")!;
    expect(tech.hasAttribute("open")).toBe(false);
    expect(tech.textContent).toContain("aaaaaaaa…aaaa");
    expect(tech.textContent).toContain("bbbbbbbb…bbbb");
    // R1: version and run stay outside the fold
    const visible = within(screen.getByLabelText("Binding values")).getByText("Case version").closest("dl")!;
    expect(visible.closest("details")).toBeNull();
    expect(visible.textContent).toContain("Run");
  });

  it("keeps version and run on one line in view under the buttons, then Technical details folded", () => {
    const { container } = render(<DecisionPanel packet={packet()} decision={decision()} />);
    const line = within(screen.getByLabelText("Binding values")).getByText("Case version").closest("dl")!;
    expect(line.classList.contains("binding-line")).toBe(true);
    const actions = container.querySelector(".decision-panel .actions")!;
    const tech = container.querySelector(".decision-panel details.tech")!;
    // DOCUMENT_POSITION_FOLLOWING: the buttons, then the line, then the fold; the line itself is never folded away.
    expect(actions.compareDocumentPosition(line) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(line.compareDocumentPosition(tech) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(line.closest("details")).toBeNull();
  });
});

describe("history", () => {
  it("marks the newest status", () => {
    render(
      <StatusHistory
        detail={detail({
          status_history: [
            { status: "DRAFT", at: "2026-12-21T08:49:00Z" },
            { status: "AWAITING_APPROVAL", at: "2026-12-21T08:50:00Z" },
          ],
        } as Partial<CaseDetail>)}
      />,
    );
    const items = screen.getAllByRole("listitem");
    expect(items[1]?.className).toBe("timeline-newest");
    expect(items[0]?.className).toBe("");
  });
});

describe("banner polish", () => {
  it("cuts the cover to 2 decimals, rounded down, never up", () => {
    expect(twoDecimalsDown("1.3188")).toBe("1.31");
    expect(twoDecimalsDown("1.3199")).toBe("1.31");
    expect(twoDecimalsDown("1.4")).toBe("1.40");
    expect(twoDecimalsDown("2")).toBe("2.00");
    expect(twoDecimalsDown("-1.3112")).toBe("-1.32");
    expect(twoDecimalsDown("-0.50")).toBe("-0.50");
    expect(twoDecimalsDown("n/a")).toBe("n/a");
  });

  it("writes the cover limit in words", () => {
    const rules = [{ rule_id: "POL-DSCR-001", rule_kind: "HARD", outcome: "PASS", observed_text: "1.3188", threshold_text: "GTE 1.25", ev_ids: [] }];
    const { container } = render(
      <DecisionBanner
        packet={packet({ policy_results: rules } as unknown as Partial<ReviewPacket>)}
        detail={detail()}
        onEvidence={() => undefined}
        decision={decision()}
        canDecide
      />,
    );
    expect(container.textContent).toContain("1.25 or more");
    expect(container.textContent).not.toContain("GTE");
  });

  it("says which objections are open in words, not codes", () => {
    const o = (blocker_class: string, status = "OPEN") => ({ blocker_class, status }) as unknown as Decision["objections"][number];
    expect(openObjectionWords([o("HARD"), ...Array.from({ length: 12 }, () => o("OVERRIDABLE"))])).toBe(
      "1 hard and 12 other objections are open",
    );
    expect(openObjectionWords([o("HARD")])).toBe("1 hard objection is open");
    expect(openObjectionWords([o("OVERRIDABLE"), o("OVERRIDABLE", "CLEARED")])).toBe("1 objection is open");
    expect(openObjectionWords([o("OVERRIDABLE", "CLEARED")])).toBeNull();
    const { container } = render(
      <DecisionBanner
        packet={packet({ blocking: { blocked: true, open_objections: 2, open_hard: 1, open_critical: 1, reasons: ["CHK_POLICY_HARD", "CHK_MISSING_MONTHS"] } })}
        detail={detail()}
        onEvidence={() => undefined}
        decision={decision({ blocked: true, objections: [o("HARD"), o("OVERRIDABLE")] })}
        canDecide
      />,
    );
    expect(container.textContent).toContain("1 hard and 1 other objections are open");
    expect(container.textContent).not.toContain("CHK_");
  });
});
