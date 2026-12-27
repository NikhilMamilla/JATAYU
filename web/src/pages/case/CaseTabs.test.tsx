// The case page split into tabs (UI guide v2 page 15). All five panels stay mounted and closed ones are hidden, so a
// half-typed answer survives a tab change; the decision panel sits beside the tabs and is the only place to decide.
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../../errors";
import type { CaseDetail, ReviewPacket } from "../../api/types";
import { CaseDetailPage } from "../CaseDetailPage";

const api = vi.hoisted(() => ({ getCase: vi.fn(), getReview: vi.fn(), getEvidence: vi.fn(), startRun: vi.fn(), submitDecision: vi.fn() }));
const auth = vi.hoisted(() => ({ client: {} as unknown, session: { user: { username: "u1", role: "officer" } } }));
auth.client = api;
vi.mock("../../auth/AuthContext", () => ({ useAuth: () => auth }));

const detail = {
  case_id: "CASE-C001",
  applicant_label: "SYNTHETIC C",
  requested_amount_paise: 120_000_000,
  status: "AWAITING_APPROVAL",
  case_version: 4,
  status_history: [{ status: "AWAITING_APPROVAL", at: "2026-12-21T05:00:00Z" }],
} as unknown as CaseDetail;

const packet = {
  case_id: "CASE-C001",
  case_version: 4,
  run_no: 1,
  status: "AWAITING_APPROVAL",
  proposal_hash: "a".repeat(64),
  cam_hash: "b".repeat(64),
  proposal: { amount_paise: 100, tenure_months: 12, emi_paise: 10, risk_grade: "C" },
  blocking: { blocked: true, open_objections: 1, open_hard: 0, open_critical: 1, reasons: ["HIDDEN_TEXT"] },
  cam: {
    sentences: [{ sentence_id: "S1", section: "Cash flow", text: "Stable.", ev_ids: ["ev:A:T:p001:r001"], status: "OK" }],
    limitations: [],
    deleted_count: 0,
  },
  objections: [
    {
      objection_id: "O1",
      code: "HIDDEN_TEXT",
      severity: "CRITICAL",
      blocker_class: "OVERRIDABLE",
      status: "OPEN",
      text: "Hidden text on page 3.",
      ev_ids: [],
      answer_text: null,
    },
  ],
  policy_results: [
    { rule_id: "POL-DSCR-001", rule_kind: "HARD", outcome: "PASS", observed_text: "1.40", threshold_text: ">= 1.25", ev_ids: [] },
  ],
} as unknown as ReviewPacket;

async function openCase(over: object = {}) {
  api.getCase.mockResolvedValue({ ...detail, ...over });
  api.getReview.mockResolvedValue(packet);
  render(
    <MemoryRouter initialEntries={["/cases/CASE-C001"]}>
      <Routes>
        <Route path="/cases/:caseId" element={<CaseDetailPage />} />
      </Routes>
    </MemoryRouter>,
  );
  await screen.findByRole("heading", { level: 1 });
}

beforeEach(() => {
  api.getCase.mockReset();
  api.getReview.mockReset();
  api.getEvidence.mockReset();
});

describe("case tabs", () => {
  it("shows seven tabs, Objections with the open count, the case id in the title and the panel beside them", async () => {
    await openCase();
    expect(document.querySelector("#case-title")?.textContent).toContain("CASE-C001");
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual([
      "Summary",
      "Rules",
      "Memo",
      "Objections 1",
      "Documents",
      "Tools", "History",
    ]);
    expect(screen.getByRole("tab", { name: "Summary" }).getAttribute("aria-selected")).toBe("true");
    // every panel is mounted; only the open one is visible
    const panels = document.querySelectorAll('[role="tabpanel"]');
    expect(panels).toHaveLength(7);
    expect([...panels].filter((p) => !p.hasAttribute("hidden")).map((p) => p.id)).toEqual(["panel-summary"]);
    expect(document.querySelector("section #decision-title")).not.toBeNull();
    expect(document.querySelectorAll("aside.card")).toHaveLength(0);
  });

  it("keeps a half-typed answer when the officer switches tabs", async () => {
    await openCase();
    const user = userEvent.setup();
    await user.click(screen.getByRole("tab", { name: "Objections 1" }));
    await user.type(screen.getByLabelText(/Answer \(at least 10/), "Half an ans");
    await user.click(screen.getByRole("tab", { name: "Rules" }));
    expect(screen.getByRole("tabpanel").textContent).toContain("POL-DSCR-001");
    expect(screen.getByRole("tabpanel").textContent).toContain("Passed");
    await user.click(screen.getByRole("tab", { name: "Objections 1" }));
    expect((screen.getByLabelText(/Answer \(at least 10/) as HTMLTextAreaElement).value).toBe("Half an ans");
  });

  it("opens the evidence viewer from a chip in the Memo tab", async () => {
    api.getEvidence.mockReturnValue(new Promise(() => undefined));
    await openCase();
    const user = userEvent.setup();
    await user.click(screen.getByRole("tab", { name: "Memo" }));
    // one source chip per memo sentence (guide v2 page 17); the proof viewer takes the place of the page
    await user.click(within(screen.getByRole("tabpanel")).getByRole("button", { name: "1 transaction" }));
    expect(api.getEvidence).toHaveBeenCalledWith("CASE-C001", "ev:A:T:p001:r001");
    expect(screen.getByRole("region", { name: "Evidence viewer" })).toBeTruthy();
    expect(document.querySelector<HTMLElement>(".case-page")?.hidden).toBe(true);
    await user.keyboard("{Escape}"); // back on the same tab, at the same chip
    expect(document.querySelector<HTMLElement>(".case-page")?.hidden).toBe(false);
    expect(document.activeElement).toBe(within(screen.getByRole("tabpanel")).getByRole("button", { name: "1 transaction" }));
  });
});

describe("decision banner on the page", () => {
  it("T-UI-185: shows a colleague's decision when they were faster", async () => {
    await openCase();
    const user = userEvent.setup();
    const taken = { ...detail, status: "REJECTED", case_version: 5, last_decision: { kind: "REJECT", decided_by: "admin1", decided_by_role: "admin", decided_at: "2026-12-27T08:00:00Z", reason_text: "Papers do not fit.", run_no: 1 } };
    api.getCase.mockResolvedValue(taken);
    api.getReview.mockResolvedValue({ ...packet, status: "REJECTED", case_version: 5 });
    api.submitDecision.mockRejectedValue(new ApiError("E-DEC-001", 409, false, null));
    await user.type(screen.getByLabelText(/^Your reason/), "I send this back for a clear copy.");
    await user.click(screen.getByRole("button", { name: "Send back" }));
    await user.click(screen.getByRole("button", { name: "Yes, send it back" }));
    expect(await screen.findByText(/The admin rejected this case/)).toBeTruthy();
    expect(document.body.textContent).toContain("Rejected");
    expect(document.body.textContent).not.toMatch(/do not agree|once the agents have finished/);
  });

  it("follows an answer: Blocked becomes Can be approved once the only blocking objection is answered", async () => {
    const answered = { ...packet.objections[0], status: "CLEARED", answer_text: "Checked: not evidence at all." };
    (api as unknown as Record<string, unknown>).answerObjection = vi.fn(async () => answered);
    await openCase();
    expect(document.querySelector(".decision-banner .banner-word")?.textContent).toBe("Blocked");
    const user = userEvent.setup();
    await user.click(screen.getByRole("tab", { name: "Objections 1" }));
    await user.type(screen.getByLabelText(/Answer \(at least 10/), "Checked: not evidence at all.");
    await user.click(screen.getByRole("button", { name: "Answer objection" }));
    expect(await screen.findByText("Answer: Checked: not evidence at all.")).toBeTruthy();
    expect(document.querySelector(".decision-banner .banner-word")?.textContent).toBe("Can be approved");
    expect(screen.getByRole("tab", { name: "Objections 0" })).toBeTruthy();
  });
});

describe("a decided case", () => {
  const last_decision = { kind: "REJECT", reason_text: "Too risky.", decided_by_name: "officer1", decided_by_role: "officer", decided_at: "2026-12-26T05:50:00Z", run_no: 1 };
  const box = { kind: "REJECTED", can_send: true, email: "a@b.example", note: null, reasons: [], reason: null, warn_words: [], messages: [], drafts: [{ language: "en", reason: null, subject: "S", text: "Dear customer" }] };
  const withMessages = (value: object) => { (api as Record<string, unknown>).getMessageBox = vi.fn().mockResolvedValue(value); };
  afterEach(() => { delete (api as Record<string, unknown>).getMessageBox; });

  it("has Tell customer as its last tab, opens on Summary, and the card opens the tab", async () => {
    withMessages(box);
    await openCase({ status: "REJECTED", last_decision });
    expect(screen.getAllByRole("tab").at(-1)?.textContent).toBe("Tell customer");
    expect(screen.getByRole("tab", { name: "Summary" }).getAttribute("aria-selected")).toBe("true");
    expect(screen.queryByRole("button", { name: /Delete/ })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Tell the customer" }));
    expect(screen.getByRole("tab", { name: "Tell customer" }).getAttribute("aria-selected")).toBe("true");
    expect(((await screen.findByLabelText("The message")) as HTMLTextAreaElement).value).toBe("Dear customer");
  });

  it("an open case has no such tab", async () => {
    withMessages({ ...box, kind: null, drafts: [] });
    await openCase();
    expect(screen.queryByRole("tab", { name: "Tell customer" })).toBeNull();
  });

  it("the tab is never empty when nothing was sent and nothing can be", async () => {
    withMessages({ ...box, can_send: false, drafts: [] });
    await openCase({ status: "REJECTED", last_decision });
    await userEvent.click(screen.getByRole("tab", { name: "Tell customer" }));
    expect(await screen.findByText("Nothing was sent to the customer.")).toBeTruthy();
  });
});
