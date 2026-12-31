// T-UI-130..139, 153..154, 175..176: the Summary tab (UI guide v2, pages 15 and 16): exactly one key box (circular trading with the money
// circle, or the proposed loan), up to 3 policy rules with failed and not checked first, then "Worth a look".
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import type { CaseDetail, FindingView, PolicyResultView, ReviewPacket } from "../../api/types";
import { CaseDetailPage } from "../CaseDetailPage";
import { SummaryTab } from "./SummaryTab";

const api = vi.hoisted(() => ({ getCase: vi.fn(), getReview: vi.fn(), getEvidence: vi.fn(), startRun: vi.fn() }));
const auth = vi.hoisted(() => ({ client: {} as unknown, session: { user: { username: "u1", role: "officer" } } }));
auth.client = api;
vi.mock("../../auth/AuthContext", () => ({ useAuth: () => auth }));

const CYCLE_EVS = [1, 2, 3, 4, 5, 6].map((r) => `ev:2DE144:T:p001:r00${r}`);

const detail = {
  case_id: "CASE-RW-B",
  applicant_label: "SYNTHETIC B",
  requested_amount_paise: 200_000_000,
  status: "AWAITING_APPROVAL",
  case_version: 4,
  status_history: [{ status: "AWAITING_APPROVAL", at: "2026-12-21T05:00:00Z" }],
} as unknown as CaseDetail;

type Circle = NonNullable<FindingView["money_circle"]>;

function finding(over: Partial<FindingView> & { money_circle?: Circle | null } = {}): FindingView {
  return {
    finding_id: "F1",
    agent: "fraud",
    code: "CIRCULAR_TRADING",
    severity: "CRITICAL",
    text: "The check CIRCULAR_TRADING raised a flag covering 6 transactions, listed in the evidence.",
    ev_ids: CYCLE_EVS,
    ...over,
  } as FindingView;
}

const CIRCLE: Circle = {
  parties: [
    { label: "account A", is_applicant: true },
    { label: "account B", is_applicant: false },
    { label: "account C", is_applicant: false },
  ],
  amount_paise: 5_000_000,
  elapsed_days: 40,
  trips: 1,
};

function rule(rule_id: string, outcome: PolicyResultView["outcome"], rule_kind: "HARD" | "SOFT" = "HARD"): PolicyResultView {
  return { rule_id, outcome, rule_kind, observed_text: "1", threshold_text: "EQ 0", ev_ids: [] };
}

const CLEAN_RULES = [
  "POL-AMT-001", "POL-BNC-001", "POL-BUR-001", "POL-BUR-002", "POL-CON-001", "POL-CSH-001", "POL-DSCR-001",
  "POL-FRD-001", "POL-KYC-001", "POL-REC-001", "POL-RSK-001", "POL-SEC-001", "POL-TEN-001", "POL-UDY-001", "POL-VIN-001",
].map((id) => rule(id, "PASS", id.startsWith("POL-BUR") || ["POL-CON-001", "POL-CSH-001", "POL-REC-001"].includes(id) ? "SOFT" : "HARD"));

const BLOCKED_RULES = CLEAN_RULES.map((r) =>
  r.rule_id === "POL-FRD-001" || r.rule_id === "POL-REC-001"
    ? { ...r, outcome: "FAIL" as const }
    : r.rule_id === "POL-CON-001"
      ? { ...r, outcome: "UNKNOWN" as const }
      : r,
);

function packet(over: Partial<ReviewPacket> = {}): ReviewPacket {
  return {
    case_id: "CASE-RW-B",
    case_version: 4,
    run_no: 1,
    status: "AWAITING_APPROVAL",
    proposal_hash: "a".repeat(64),
    cam_hash: "b".repeat(64),
    proposal: {
      proposal_id: "P1",
      proposal_hash: "a".repeat(64),
      amount_paise: 200_000_000,
      tenure_months: 36,
      rate_bp: 1100,
      emi_paise: 6_547_744,
      risk_grade: "A",
      binding_constraint: "REQUESTED",
      scenarios: [],
    },
    blocking: { blocked: false, open_objections: 0, open_hard: 0, open_critical: 0, reasons: [] },
    cam: { sentences: [], limitations: [], deleted_count: 0 },
    objections: [],
    findings: [],
    metrics: [],
    policy_results: CLEAN_RULES,
    synthetic: true,
    ...over,
  } as unknown as ReviewPacket;
}

const cleanupOne = cleanup;

function summary(p: ReviewPacket, onEvidence = vi.fn()) {
  const view = render(<SummaryTab packet={p} detail={detail} onEvidence={onEvidence} />);
  return { ...view, onEvidence };
}

function ruleRows(container: HTMLElement): string[][] {
  return Array.from(container.querySelectorAll(".summary-rules tbody tr")).map((tr) =>
    [...Array.from(tr.querySelectorAll("td")).slice(0, 2), tr.lastElementChild!].map((td) => td.textContent ?? ""),
  );
}

describe("SummaryTab", () => {
  it("T-UI-130: circular trading: one key box, the title with the number of parties, the circle and its sources", async () => {
    const { container, onEvidence } = summary(
      packet({ findings: [finding({ money_circle: CIRCLE })], policy_results: BLOCKED_RULES }),
    );
    expect(container.querySelectorAll(".keybox")).toHaveLength(1);
    const key = container.querySelector(".keybox") as HTMLElement;
    expect(within(key).getByText("Circular trading · Critical")).toBeTruthy();
    expect(within(key).getByRole("heading", { name: "Money went round 3 parties and came back" })).toBeTruthy();
    expect(within(key).getByRole("img", { name: /^Money went from the applicant \(account A\)/ })).toBeTruthy();
    expect(within(key).getByText("₹50,000 went round once and came back to the applicant in 40 days")).toBeTruthy();
    await userEvent.click(within(key).getByRole("button", { name: "6 transactions" }));
    expect(onEvidence).toHaveBeenCalledWith(CYCLE_EVS);
  });

  it("T-UI-131: no money circle from the server: the key box shows the finding's sentence instead", () => {
    const f = finding({ money_circle: null });
    const { container } = summary(packet({ findings: [f] }));
    expect(container.querySelectorAll(".keybox")).toHaveLength(1);
    expect(within(container.querySelector(".keybox") as HTMLElement).getByText(f.text)).toBeTruthy();
    expect(container.querySelector(".keybox svg.money-circle")).toBeNull();
  });

  it("T-UI-132: no circular trading: the proposed loan is the key box, as on page 16", () => {
    const { container } = summary(packet());
    expect(container.querySelectorAll(".keybox")).toHaveLength(1);
    const key = container.querySelector(".keybox") as HTMLElement;
    expect(within(key).getByText("Proposed loan")).toBeTruthy();
    expect(within(key).getByRole("heading", { name: "The full amount fits inside policy" })).toBeTruthy();
    const facts = Array.from(key.querySelectorAll(".summary-loan div")).map((d) => [
      d.querySelector("dt")?.textContent,
      d.querySelector("dd")?.textContent,
    ]);
    expect(facts).toEqual([
      ["Amount", "₹20,00,000"],
      ["Tenure", "36 months"],
      ["Rate", "11% a year"],
      ["Limited by", "the request"],
    ]);
  });

  it.each([
    ["POLICY_CAP", 1150, "The loan is limited by a rule, not the request", "the policy limit", "11.5% a year"],
    ["DSCR_CAPACITY", 1075, "The loan is limited by a rule, not the request", "cover after the loan", "10.75% a year"],
  ])("T-UI-133: %s: title, limited by and rate in words", (binding, rate_bp, title, limitedBy, rate) => {
    const p = packet();
    const { container } = summary({ ...p, proposal: { ...p.proposal, binding_constraint: binding, rate_bp } } as ReviewPacket);
    const key = container.querySelector(".keybox") as HTMLElement;
    expect(within(key).getByRole("heading", { name: title })).toBeTruthy();
    expect(key.textContent).toContain(limitedBy);
    expect(key.textContent).toContain(rate);
  });

  it("T-UI-134: blocked case: failed first, then not checked; hard before soft; plain words and a result chip", () => {
    const { container } = summary(packet({ findings: [finding({ money_circle: CIRCLE })], policy_results: BLOCKED_RULES }));
    expect(screen.getByRole("heading", { name: "Policy rules: 12 of 15 passed" })).toBeTruthy();
    const heads = Array.from(container.querySelectorAll(".summary-rules th")).map((th) => th.textContent);
    expect(heads).toEqual(["Rule", "Type", "Found", "Needed", "Result"]);
    expect(ruleRows(container)).toEqual([
      ["Critical fraud flags", "Hard", "Failed"],
      ["GST matches the bank", "Soft", "Failed"],
      ["Largest single payer", "Soft", "Not checked"],
    ]);
  });

  it("T-UI-135: clean case: the three most important rules, as on page 16", () => {
    const { container } = summary(packet());
    expect(screen.getByRole("heading", { name: "Policy rules: 15 of 15 passed" })).toBeTruthy();
    expect(ruleRows(container)).toEqual([
      ["Cover after the loan", "Hard", "Passed"],
      ["Critical fraud flags", "Hard", "Passed"],
      ["Cheque bounces", "Hard", "Passed"],
    ]);
  });

  it("T-UI-136: low findings are shown under Worth a look with their sources; with none, there is no such box", async () => {
    const low = finding({
      finding_id: "F2",
      code: "ROUND_TRIPPING",
      severity: "LOW",
      text: "3 pairs of payments may come from the same party.",
      money_circle: undefined,
    });
    const { onEvidence, unmount } = summary(packet({ findings: [low] }));
    const box = screen.getByRole("heading", { name: "Worth a look" }).closest(".box") as HTMLElement;
    expect(box.textContent).toContain("3 pairs of payments may come from the same party. Low severity.");
    await userEvent.click(within(box).getByRole("button", { name: "6 transactions" }));
    expect(onEvidence).toHaveBeenCalledWith(CYCLE_EVS);
    unmount();
    summary(packet());
    expect(screen.queryByRole("heading", { name: "Worth a look" })).toBeNull();
  });

  it("T-UI-153: several 'may be one party' findings make one plain sentence, without the score, with all sources", () => {
    const same = (n: number) =>
      finding({
        finding_id: `S${n}`,
        code: "POSSIBLE_SAME_PARTY",
        severity: "LOW",
        text: `Two counterparty names may be one party (score 91${n}0 bp); not merged.`,
        ev_ids: [`ev:2DE144:T:p002:r00${n}`, `ev:2DE144:T:p003:r00${n}`],
      });
    summary(packet({ findings: [same(1), same(2), same(3)] }));
    const box = screen.getByRole("heading", { name: "Worth a look" }).closest(".box") as HTMLElement;
    const items = within(box).getAllByRole("listitem");
    expect(items).toHaveLength(1);
    expect(items[0]?.textContent).toContain("3 pairs of counterparty names may be one party; not merged. Low severity.");
    expect(box.textContent).not.toMatch(/score|bp\b/);
    expect(within(box).getByRole("button", { name: "6 transactions" })).toBeTruthy();
    cleanupOne();
    summary(packet({ findings: [same(1)] }));
    expect(screen.getByText("Two counterparty names may be one party; not merged. Low severity.")).toBeTruthy();
  });

  it("T-UI-154: findings from the policy agent are left out of Worth a look: the rules already show them", () => {
    const policyLow = finding({ finding_id: "P1", agent: "policy", code: "POLICY_SOFT_FAIL", severity: "LOW", text: "A soft rule failed." });
    summary(packet({ findings: [policyLow] }));
    expect(screen.queryByRole("heading", { name: "Worth a look" })).toBeNull();
    expect(screen.queryByText(/A soft rule failed/)).toBeNull();
  });

  it("T-UI-175: no loan proposed (NONE_FEASIBLE): the title says so and amount, tenure and rate are dashes", () => {
    const p = packet();
    const proposal = { ...p.proposal, binding_constraint: "NONE_FEASIBLE", amount_paise: 0, tenure_months: 0, rate_bp: 0 };
    const { container } = summary({ ...p, proposal } as ReviewPacket);
    const key = container.querySelector(".keybox") as HTMLElement;
    expect(within(key).getByRole("heading", { name: "No loan is proposed" })).toBeTruthy();
    const facts = Array.from(key.querySelectorAll(".summary-loan div")).map((d) => [
      d.querySelector("dt")?.textContent,
      d.querySelector("dd")?.textContent,
    ]);
    expect(facts).toEqual([
      ["Amount", "—"],
      ["Tenure", "—"],
      ["Rate", "—"],
      ["Limited by", "no loan fits"],
    ]);
    expect(key.textContent).not.toMatch(/₹0|0% a year|No loan fits inside policy/);
  });

  it("T-UI-176: an INCONCLUSIVE risk grade adds one line; a concluded grade adds nothing", () => {
    const p = packet();
    const none = { ...p.proposal, binding_constraint: "NONE_FEASIBLE", amount_paise: 0, risk_grade: "INCONCLUSIVE" };
    const { unmount } = summary({ ...p, proposal: none } as ReviewPacket);
    expect(screen.getByText("The risk grade could not be concluded.")).toBeTruthy();
    unmount();
    summary(p);
    expect(screen.queryByText("The risk grade could not be concluded.")).toBeNull();
  });

  it("T-UI-137: never a risk score or the cover before the loan (DSCR 3.33)", () => {
    const metrics = [
      { code: "DSCR", value_text: "3.33", unit: "RATIO", status: "OK", ev_ids: [] },
      { code: "DSCR_PROFORMA", value_text: "1.44", unit: "RATIO", status: "OK", ev_ids: [] },
    ];
    const { container } = summary(packet({ metrics } as unknown as Partial<ReviewPacket>));
    expect(container.textContent).not.toContain("3.33");
    expect(container.querySelector(".figures")?.textContent).toBe("Cover after this loan1.44times the debt payments");
    expect(container.textContent).not.toMatch(/risk score/i);
  });

  it("T-UI-138: a packet with fewer fields than today's API still shows one key box and no crash", () => {
    const thin = {
      ...packet(),
      findings: undefined,
      proposal: { amount_paise: 100, tenure_months: 12, emi_paise: 10, risk_grade: "C" },
    } as unknown as ReviewPacket;
    const { container } = summary(thin);
    expect(container.querySelectorAll(".keybox")).toHaveLength(1);
    expect(container.textContent).toContain("₹1");
  });

  it("T-UI-139: on the case page, a chip with several sources opens one proof viewer listing them all", async () => {
    api.getCase.mockResolvedValue(detail);
    api.getReview.mockResolvedValue(packet({ findings: [finding({ money_circle: CIRCLE })] }));
    api.getEvidence.mockReturnValue(new Promise(() => undefined));
    render(
      <MemoryRouter initialEntries={["/cases/CASE-RW-B"]}>
        <Routes>
          <Route path="/cases/:caseId" element={<CaseDetailPage />} />
        </Routes>
      </MemoryRouter>,
    );
    await screen.findByRole("heading", { level: 1 });
    // The circle is in the key box and, since K3, also a line of the red flags at the top: either chip opens the viewer.
    expect(screen.getAllByRole("button", { name: "6 transactions" })).toHaveLength(2);
    await userEvent.click(within(document.querySelector(".keybox") as HTMLElement).getByRole("button", { name: "6 transactions" }));
    const panel = screen.getByRole("region", { name: "Evidence viewer" });
    expect(within(panel).getAllByRole("button", { name: /^Open evidence / })).toHaveLength(6);
    expect(api.getEvidence).toHaveBeenCalledWith("CASE-RW-B", CYCLE_EVS[0]);
    expect(document.querySelector(".evidence-list")).toBeNull(); // the old block under the page is gone
  });

  it("T-UI-198: the Summary tab passes on that other payments also fit, and says nothing when it is not known", () => {
    const { container, unmount } = summary(
      packet({ findings: [finding({ money_circle: { ...CIRCLE, other_sets_fit: true } })], policy_results: BLOCKED_RULES }),
    );
    expect(within(container.querySelector(".keybox") as HTMLElement).getByText("Other payments also fit this pattern. Ask for the bills.")).toBeTruthy();
    unmount();
    const again = summary(packet({ findings: [finding({ money_circle: { ...CIRCLE, other_sets_fit: null } })], policy_results: BLOCKED_RULES }));
    expect(again.container.textContent).not.toMatch(/other payments|only one/i);
  });
});
