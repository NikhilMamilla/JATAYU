// The "Step by step" screen: it says only what the server sent, in the agents' order. Synthetic data.
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { CaseDetail, ReviewPacket, WorkflowView } from "../../api/types";
import { StepsView } from "./StepsView";
import { buildSteps, ratioText } from "./story";

afterEach(cleanup);

const EV = "ev:112660:T:p001:r005";
const AGENTS = ["intake", "cash_flow", "fraud", "credit_risk", "policy", "structuring", "challenger", "cam_writer"];

function workflow(over: Partial<WorkflowView> = {}): WorkflowView {
  return {
    case_id: "CASE-T1",
    status: "AWAITING_APPROVAL",
    run_no: 1,
    documents: [{ doc_id: "D1", doc_type: "BANK_STATEMENT", page_count: 1, read_status: "PARSED" }],
    steps: AGENTS.map((agent) => ({ agent, state: "DONE" as const })),
    months: [{ label: "2025-04", inflow_paise: 8002364, outflow_paise: 7799934 }],
    metrics: [
      { agent: "cash_flow", code: "TOTAL_INFLOW", value_text: "29002022", unit: "PAISE", status: "PARTIAL", ev_ids: [EV] },
      { agent: "cash_flow", code: "TOTAL_INFLOW_ADJ", value_text: "24002022", unit: "PAISE", status: "PARTIAL", ev_ids: [EV] },
      { agent: "cash_flow", code: "AVG_MONTHLY_TURNOVER", value_text: "9667341", unit: "PAISE", status: "PARTIAL", ev_ids: [EV] },
    ],
    risk: {
      grade: "E",
      score_points: 92,
      max_points: 100,
      factors: [{ factor_code: "BUREAU_SCORE_F", observed_text: "760", points: 20, max_points: 20, status: "OK", ev_ids: [EV] }],
      caps: [{ cap_code: "CAP_CRITICAL_FRAUD", capped_at: "E" }],
    },
    messages: [
      { frm: "fraud", to: "cash_flow", kind: "REQUEST_RECHECK", code: "RECHECK_INFLOW_EXCLUDING", text: "Re-check inflow <b>now</b>", ev_ids: [EV] },
    ],
    synthetic: true,
    ...over,
  };
}

const detail = {
  case_id: "CASE-T1",
  applicant_label: "Talari Traders",
  status: "AWAITING_APPROVAL",
  case_version: 4,
  status_history: [],
} as unknown as CaseDetail;

const packet = {
  proposal: { amount_paise: 200000000, tenure_months: 36, emi_paise: 7638091, rate_bp: 2200, risk_grade: "E", binding_constraint: "REQUESTED" },
  cam: { sentences: [] },
  objections: [{ objection_id: "O1", code: "CHK_POLICY_HARD", blocker_class: "HARD", ev_ids: [EV] }],
  policy_results: [{ rule_id: "POL-FRD-001", rule_kind: "HARD", outcome: "FAIL", ev_ids: [EV] }],
  findings: [],
  blocking: { blocked: true },
} as unknown as ReviewPacket;

const TALKS: WorkflowView["messages"] = [
  { frm: "intake", to: "cash_flow", kind: "FINDING", code: "ROW_IN_DOUBT", text: "One row does not fit.", ev_ids: [EV] },
  { frm: "cash_flow", to: "challenger", kind: "ANSWER", code: "ROW_IN_DOUBT_ANSWER", text: "Without it ₹1.00 came in.", ev_ids: [EV] },
  { frm: "challenger", to: "structuring", kind: "OBJECTION", code: "STRESS_COVER", text: "What if the cash is lower?", ev_ids: [EV] },
  { frm: "structuring", to: "challenger", kind: "ANSWER", code: "STRESS_COVER_ANSWER", text: "The cover would be 1.18.", ev_ids: [EV] },
];

function show(w = workflow(), p: ReviewPacket | null = packet, d = detail) {
  const onEvidence = vi.fn();
  render(
    <MemoryRouter>
      <StepsView workflow={w} packet={p} detail={d} onEvidence={onEvidence} keys />
    </MemoryRouter>,
  );
  return onEvidence;
}

describe("StepsView", () => {
  it("lists the eight agents and then the officer", () => {
    show();
    const rail = screen.getByRole("list", { name: "Steps" });
    expect(within(rail).getAllByRole("button")).toHaveLength(9);
    expect(within(rail).getAllByRole("button")[8]?.textContent).toContain("The officer");
  });

  it("opens every step with what was looked at, what was found and what comes next", async () => {
    show();
    for (const button of within(screen.getByRole("list", { name: "Steps" })).getAllByRole("button")) {
      await userEvent.click(button);
      const terms = [...document.querySelectorAll(".step-brief dt")].map((t) => t.textContent);
      expect(terms).toEqual(["Looked at", "Found", "Next"]);
      for (const text of document.querySelectorAll(".step-brief dd")) expect(text.textContent?.length).toBeGreaterThan(5);
    }
  });

  it("gives the loan step no green tick when the case is blocked", () => {
    const p = { ...packet, proposal: { ...packet.proposal, binding_constraint: "REQUESTED" }, blocking: { ...packet.blocking, blocked: true } } as ReviewPacket;
    const step = buildSteps(workflow(), p, detail).find((s) => s.id === "structuring");
    expect(step).toMatchObject({ result: "Fits the cash, but blocked", tone: "warn" });
  });

  it("moves with Next and with the arrow keys", async () => {
    show();
    await userEvent.click(screen.getByRole("button", { name: /^Next: Cash flow/ }));
    expect(screen.getByRole("heading", { name: "Cash flow" })).toBeTruthy();
    await userEvent.keyboard("{ArrowRight}");
    expect(screen.getByRole("heading", { name: "Fraud" })).toBeTruthy();
    await userEvent.keyboard("{ArrowLeft}{ArrowLeft}{ArrowLeft}");
    expect(screen.getByRole("heading", { name: "Intake" })).toBeTruthy();
  });

  it("shows the message Fraud sent as plain text, both totals, and opens its evidence", async () => {
    const onEvidence = show();
    await userEvent.click(screen.getByRole("button", { name: /^Fraud/ }));
    expect(screen.getByText(/Re-check inflow <b>now<\/b>/)).toBeTruthy();
    expect(screen.getByText("₹2,90,020.22")).toBeTruthy();
    expect(screen.getByText("₹2,40,020.22")).toBeTruthy();
    await userEvent.click(within(screen.getByLabelText("Message between two agents")).getByRole("button"));
    expect(onEvidence).toHaveBeenCalledWith([EV]);
  });

  it("says why good points still end in grade E", async () => {
    show();
    await userEvent.click(screen.getByRole("button", { name: /^Credit risk/ }));
    expect(screen.getByText(/a critical fraud flag caps the grade at E/)).toBeTruthy();
  });

  it("offers no approval on a blocked case", async () => {
    show();
    await userEvent.click(screen.getByRole("button", { name: /^The officer/ }));
    expect(screen.getByText("Blocked")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /approve for sanction/i })).toBeNull();
  });

  const passed = [{ rule_id: "POL-DSCR-001", rule_kind: "HARD", outcome: "PASS" }];

  it("does not speak of a missing button when only a hard objection blocks: the button is there, switched off", async () => {
    show(workflow(), { ...packet, policy_results: passed, blocking: { blocked: true, open_hard: 1 } } as unknown as ReviewPacket);
    await userEvent.click(screen.getByRole("button", { name: /^The officer/ }));
    expect(screen.getByText("A hard rule or a hard objection blocks this case, so nobody can approve it.")).toBeTruthy();
    expect(screen.queryByText(/no (Sign and )?approve button/i)).toBeNull();
  });

  it("asks for answers when only objections that the officer can answer are open", async () => {
    const objections = [{ objection_id: "O1", code: "CHK_STRESS", blocker_class: "OVERRIDABLE", ev_ids: [EV] }];
    show(workflow(), { ...packet, policy_results: passed, objections, blocking: { blocked: true, open_hard: 0 } } as unknown as ReviewPacket);
    await userEvent.click(screen.getByRole("button", { name: /^The officer/ }));
    expect(screen.getByText("Open objections need an answer before anyone can approve this case.")).toBeTruthy();
    expect(screen.getByText("Answer them in the Objections tab, reject the case, or send it back.")).toBeTruthy();
    expect(screen.queryByText(/nobody can approve it/)).toBeNull();
  });

  it("follows the working agent and never calls a waiting file read", () => {
    const steps = AGENTS.map((agent, i) => ({ agent, state: i === 0 ? ("WORKING" as const) : ("WAITING" as const) }));
    const documents = [{ doc_id: "D1", doc_type: "BANK_STATEMENT", page_count: 1, read_status: null }];
    show(workflow({ status: "RUNNING", steps, documents, metrics: [], months: [], risk: null, messages: [] }), null, { ...detail, status: "RUNNING" });
    expect(screen.getByText("0 of 1 files done")).toBeTruthy();
    expect(screen.queryByText("Read")).toBeNull();
    expect(screen.getAllByText("Waiting").length).toBeGreaterThan(1);
  });

  it("says an agent did not run when the case stopped before it", async () => {
    const steps = AGENTS.map((agent, i) => ({ agent, state: i === 0 ? ("DONE" as const) : ("NOT_RUN" as const) }));
    show(workflow({ status: "NEEDS_DOCS", steps }), null, { ...detail, status: "NEEDS_DOCS" });
    await userEvent.click(screen.getByRole("button", { name: /^Memo/ }));
    expect(screen.getByText(/did not run, because the case stopped before it/)).toBeTruthy();
  });

  it.each(["RUNNING", "AWAITING_APPROVAL"] as const)("never says that nothing was found without a review packet (%s)", async (status) => {
    show(workflow({ status }), null, { ...detail, status });
    const rail = screen.getByRole("list", { name: "Steps" });
    expect(within(rail).getAllByText("Finished")).toHaveLength(5);
    await userEvent.click(within(rail).getByRole("button", { name: /^Fraud/ }));
    expect(screen.queryByText(/nothing serious|nothing found/i)).toBeNull();
    expect(within(rail).queryByText("No objection found")).toBeNull();
  });

  it("marks a check that could not run as not checked, and never as clean", async () => {
    show();
    await userEvent.click(screen.getByRole("button", { name: /^Fraud/ }));
    const row = (name: string) => screen.getByText(name).closest("li")?.textContent;
    expect(row("Bank against GST")).toContain("Could not check"); // this case has no GST figure
    expect(row("Payments that are undone")).toContain("Nothing found");
    await userEvent.click(screen.getByRole("button", { name: /^Challenger/ }));
    expect(row("Old credit report")).toContain("No objection");
    expect(screen.getAllByText("Objected")).toHaveLength(1);
  });

  it("cuts a ratio, so cover never looks better than it is", () => {
    expect([ratioText("1.3188"), ratioText("3.3333"), ratioText("2"), ratioText(undefined)]).toEqual(["1.31×", "3.33×", "2.00×", "—"]);
  });

  it("has no grade in words when the server has none", () => {
    const none = buildSteps(workflow({ risk: null }), packet, detail).find((s) => s.id === "credit_risk");
    expect(none?.result).toBe("No grade: facts missing");
  });

  it.each([
    ["Cash flow", "Intake told Cash flow", "One row does not fit.", "Cash flow answered the Challenger", "Without it ₹1.00 came in."],
    ["Challenger", "Challenger asked Structuring", "What if the cash is lower?", "Structuring answered", "The cover would be 1.18."],
  ])("shows the talk of %s, the question before the answer", async (step, asked, question, answered, answer) => {
    show(workflow({ messages: TALKS }));
    await userEvent.click(within(screen.getByRole("list", { name: "Steps" })).getByRole("button", { name: new RegExp(step) }));
    const text = screen.getByLabelText("Message between two agents").textContent ?? "";
    const at = [asked, question, answered, answer].map((words) => text.indexOf(words));
    expect(at.every((i) => i >= 0)).toBe(true);
    expect(at).toEqual([...at].sort((a, b) => a - b));
    expect(text).not.toMatch(/ROW_IN|STRESS/);
  });

  it("shows no talk when there was none", async () => {
    show(workflow({ messages: [] }));
    await userEvent.click(within(screen.getByRole("list", { name: "Steps" })).getByRole("button", { name: /Challenger/ }));
    expect(screen.queryByLabelText("Message between two agents")).toBeNull();
  });
});
