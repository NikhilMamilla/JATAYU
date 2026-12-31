// An analyst reads everything and decides nothing: no page shows a button that the server would refuse.
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";

import { CaseDetailPage } from "./CaseDetailPage";
import { DeskPage } from "./DeskPage";
import { FoolUsPage } from "./FoolUsPage";

const auth = vi.hoisted(() => ({ client: {} as Record<string, unknown>, session: { user: { username: "u1", role: "officer" } } }));
vi.mock("../auth/AuthContext", () => ({ useAuth: () => auth }));
afterEach(cleanup);

const objection = { objection_id: "O1", code: "CHK_NEAR_LIMIT", text: "Close to the limit.", severity: "MEDIUM", blocker_class: "OVERRIDABLE", status: "OPEN", ev_ids: [], answer_text: null };

async function openCase(role: string, blocked: boolean, extra: object = {}) {
  auth.session.user.role = role;
  const status = "AWAITING_APPROVAL";
  auth.client = {
    getCase: async () => ({ case_id: "C1", applicant_label: "SYNTHETIC A", requested_amount_paise: 100, status, case_version: 4, run_no: 1, updated_at: "2026-12-21T05:00:00Z", created_at: "2026-12-21T04:00:00Z", created_by: "u", synthetic: true, status_history: [] }),
    getReview: async () => ({ case_id: "C1", case_version: 4, run_no: 1, status, proposal_hash: "a".repeat(64), cam_hash: "b".repeat(64), proposal: { amount_paise: 100, tenure_months: 12, emi_paise: 10, risk_grade: "B" }, blocking: { blocked, open_objections: blocked ? 1 : 0, open_hard: 0, open_critical: 0, reasons: [] }, cam: { sentences: [], limitations: [], deleted_count: 0 }, objections: blocked ? [objection] : [], policy_results: [], findings: [], ...extra }),
    getPlan: () => new Promise(() => {}), listCases: async () => ({ items: [] }),
  };
  render(<MemoryRouter initialEntries={["/cases/C1"]}><Routes><Route path="/cases/:caseId" element={<CaseDetailPage />} /></Routes></MemoryRouter>);
  await screen.findByRole("tab", { name: /Objections/ });
}

const DECIDES = /^(Sign and approve|Reject|Send back|Answer objection|Delete case)$/;

it.each([true, false])("the analyst reads who decides, and has no button for it (open objection: %s)", async (blocked) => {
  await openCase("analyst", blocked);
  expect(screen.getByText("An officer decides this case.")).toBeTruthy();
  expect(screen.queryByText(/The decision is yours/)).toBeNull();
  expect(screen.queryByText("Your decision")).toBeNull();
  expect(screen.queryByLabelText(/Your reason/)).toBeNull();
  await userEvent.click(screen.getByRole("tab", { name: /Objections/ }));
  expect(screen.queryByLabelText(/^Answer/)).toBeNull();
  expect(screen.queryAllByRole("button", { name: DECIDES })).toEqual([]);
  if (blocked) {
    expect(screen.getByText("Close to the limit.")).toBeTruthy();
    expect(screen.getByText("Blocked")).toBeTruthy(); // what is wrong with the case stays readable
  }
});

it("the officer still has all of them", async () => {
  await openCase("officer", true);
  expect(screen.queryByText("An officer decides this case.")).toBeNull();
  await userEvent.click(screen.getByRole("tab", { name: /Objections/ }));
  expect(screen.getAllByRole("button", { name: DECIDES }).map((b) => b.textContent)).toEqual(expect.arrayContaining(["Reject", "Send back", "Answer objection"]));
});

const measured = { measured_on: "24 December 2026", note: "Made-up papers.", tricks: [{ trick: "circle", tried: 10, right: 9 }] };
const line = { case_id: "C1", name: "Talari Traders", group: "BLOCKED", missing: [], waited: "just now", blocked: true, why: "CIRCLE", amount_paise: 100, grade: "E" };

it("the analyst's desk offers no new case and no trick, and doesn't call the decision theirs", async () => {
  auth.session.user.role = "analyst";
  auth.client = { getDesk: async () => ({ waiting: [line], waiting_total: 1, cases: 1, decided: 0, asked_paise: 100, blocked_paise: 100, found: [], agents: [], measured }) };
  render(<MemoryRouter><DeskPage /></MemoryRouter>);
  expect(await screen.findByText("1 case waits for an officer")).toBeTruthy();
  expect(screen.getByRole("heading", { name: "Waiting for a decision" })).toBeTruthy();
  expect(screen.queryByRole("link", { name: /New case|Try to fool/ })).toBeNull();
  cleanup();
  auth.session.user.role = "officer";
  render(<MemoryRouter><DeskPage /></MemoryRouter>);
  expect(await screen.findByText("1 case waits for you")).toBeTruthy();
  expect(screen.getAllByRole("link", { name: /New case|Try to fool/ })).toHaveLength(2);
});

it("the analyst who types the address of the trick page gets a friendly sentence", () => {
  auth.session.user.role = "analyst";
  render(<MemoryRouter><FoolUsPage /></MemoryRouter>);
  expect(screen.getByRole("alert").textContent).toBe("Only officers and admins can make papers with a trick.");
  expect(screen.queryByRole("button")).toBeNull();
});

it.each([["analyst", false], ["officer", true]])("run the analysis again: only for who may start one (%s)", async (role, shown) => {
  auth.session.user.role = role;
  auth.client = {
    getCase: async () => ({ case_id: "C1", applicant_label: "SYNTHETIC A", requested_amount_paise: 100, status: "INTERRUPTED", case_version: 4, run_no: 1, current_run_no: 1, updated_at: "2026-12-21T05:00:00Z", created_at: "2026-12-21T04:00:00Z", created_by: "u", synthetic: true, status_history: [] }),
    getReview: async () => [],
    startRun: vi.fn(), listCases: async () => ({ items: [] }),
  };
  render(<MemoryRouter initialEntries={["/cases/C1"]}><Routes><Route path="/cases/:caseId" element={<CaseDetailPage />} /></Routes></MemoryRouter>);
  await screen.findByText("SYNTHETIC A");
  expect(screen.queryByRole("button", { name: /run .*again|start/i }) !== null).toBe(shown);
});

const TWO = "This case has two KYC records and the app can't know which one is right, so please start a new case with only the right one.";

it.each(["officer", "analyst"])("a case with two papers of one kind says it in one sentence (%s)", async (role) => {
  await openCase(role, true, { two_papers: TWO });
  expect(screen.getByText(TWO)).toBeTruthy();
});
