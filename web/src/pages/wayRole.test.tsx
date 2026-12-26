// The way to a yes is for the person who decides: the analyst's page does not even ask the server for it.
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { expect, it, vi } from "vitest";

import { CaseDetailPage } from "./CaseDetailPage";

const way = { verdict: "CLEAR", headline: "Nothing stands in the way. You decide.", steps: [], then: null, moved: [] };
const auth = vi.hoisted(() => ({ client: {} as Record<string, unknown>, session: { user: { username: "u1", role: "officer" } } }));
vi.mock("../auth/AuthContext", () => ({ useAuth: () => auth }));

async function openTools(role: string, status = "AWAITING_APPROVAL") {
  auth.session.user.role = role;
  const getWay = vi.fn().mockResolvedValue(way);
  auth.client = {
    getCase: async () => ({ case_id: "C1", applicant_label: "SYNTHETIC A", requested_amount_paise: 100, status, case_version: 4, run_no: 1, updated_at: "2026-12-21T05:00:00Z", created_at: "2026-12-21T04:00:00Z", created_by: "u", synthetic: true, status_history: [] }),
    getReview: async () => ({ case_id: "C1", case_version: 4, run_no: 1, status, proposal_hash: "a".repeat(64), cam_hash: "b".repeat(64), proposal: { amount_paise: 100, tenure_months: 12, emi_paise: 10, risk_grade: "B" }, blocking: { blocked: false, open_objections: 0, open_hard: 0, open_critical: 0, reasons: [] }, cam: { sentences: [], limitations: [], deleted_count: 0 }, objections: [], policy_results: [], findings: [] }),
    getPlan: () => new Promise(() => {}), listCases: async () => ({ items: [] }), getWay,
  };
  render(<MemoryRouter initialEntries={["/cases/C1"]}><Routes><Route path="/cases/:caseId" element={<CaseDetailPage />} /></Routes></MemoryRouter>);
  await userEvent.click(await screen.findByRole("tab", { name: /Tools/ }));
  await screen.findByText("What if the loan was different?");
  return getWay;
}

it.each(["officer", "admin"])("the %s sees it", async (role) => {
  await openTools(role);
  expect(await screen.findByText(way.headline)).toBeTruthy();
});

it("the analyst's page never asks for it", async () => {
  expect(await openTools("analyst")).not.toHaveBeenCalled();
});

it("a decided case has no way to a yes any more", async () => {
  expect(await openTools("officer", "REJECTED")).not.toHaveBeenCalled();
});

it.each([[1, 0], [2, 1]])("with %i runs the page asks %i times what changed", async (runs, asked) => {
  auth.session.user.role = "analyst";
  await openTools("analyst");
  cleanup();
  const getChanges = vi.fn().mockResolvedValue({ compared: null, result: "NONE", headline: "", detail: "", decision: null, note: null, rows: [] });
  const getCase = auth.client.getCase as () => Promise<object>;
  auth.client = { ...auth.client, getChanges, getCase: async () => ({ ...(await getCase()), current_run_no: runs }) };
  render(<MemoryRouter initialEntries={["/cases/C1"]}><Routes><Route path="/cases/:caseId" element={<CaseDetailPage />} /></Routes></MemoryRouter>);
  await screen.findByRole("tab", { name: /Tools/ });
  await waitFor(() => expect(getChanges).toHaveBeenCalledTimes(asked));
});
