// The case report: every stored code on one paper, what does not fit in a box at the top, and what it does not prove.
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";

import type { CaseReportView } from "../../api/types";
import { ApiError } from "../../errors";
import { CaseReport } from "./CaseReport";

const report = (over: Partial<CaseReportView> = {}): CaseReportView => ({
  made_at: "2026-12-28T06:00:00Z",
  case: { case_id: "C1", applicant_label: "Meruva <b>Textiles</b>", status: "APPROVED", case_version: 4, created_at: "2026-12-27T06:00:00Z", created_by_name: "officer1", synthetic: true, status_history: [],
    last_decision: { kind: "APPROVE", reason_text: "", decided_by_name: "officer2", decided_by_role: "officer", decided_at: "2026-12-28T05:00:00Z", run_no: 1 } },
  run: { run_id: "RUN-C1-0001", run_no: 1, status: "SUCCEEDED", started_at: "2026-12-27T07:00:00Z", finished_at: "2026-12-27T07:02:00Z", policy_hash: "a".repeat(64), policy_name: "synthetic", policy_version: 3, proposal_hash: "b".repeat(64), cam_hash: "c".repeat(64) },
  papers: [{ doc_id: "D1", doc_type: "BANK_STATEMENT", sha256: "d".repeat(64), page_count: 12, size_bytes: 9, file: "SAME" }],
  objections: [{ objection_id: "O", code: "X", blocker_class: "OVERRIDABLE", status: "CLEARED", text: "One buyer brings most of the money.", answer_text: "A contract was shown.", answered_by_name: "officer1", answered_at: "2026-12-28T04:00:00Z" }],
  decided_on_this: true,
  audit: { ok: true, events_checked: 57, first_broken_seq: null },
  checkpoint: { format: "saakshya-audit-checkpoint-1", seq: 57, hash: "e".repeat(64), count: 57, taken_at: "2026-12-28T06:00:00Z" },
  not_proved: ["That a paper tells the truth."],
  ...over,
} as unknown as CaseReportView);

const show = (load: () => Promise<CaseReportView>) => render(<MemoryRouter><CaseReport caseId="C1" client={{ getCaseReport: load }} /></MemoryRouter>);
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it("has every code, who opened and who approved, the trail and its limits", async () => {
  show(async () => report());
  const paper = await screen.findByRole("article");
  const text = paper.textContent ?? "";
  for (const part of ["RUN-C1-0001", ..."abcde".split("").map((c) => c.repeat(64)), "synthetic, version 3", "Bank statement", "Same file as uploaded", "A contract was shown.", "All 57 lines fit", "This run, proposal and memo (run 1)", "That a paper tells the truth."]) expect(text, part).toContain(part);
  expect(within(screen.getByRole("table", { name: "The case" })).getByText("officer1")).toBeTruthy();
  expect(within(screen.getByRole("table", { name: "The decision" })).getByText("officer2 (credit officer)")).toBeTruthy();
  expect(text).toContain("The stored files that were kept and the audit trail fit.");
  expect(paper.querySelector("b")).toBeNull(); // a name stays plain text
});

it("says at the top what does not fit", async () => {
  const base = report();
  show(async () => report({ papers: [{ ...base.papers[0]!, file: "CHANGED" }], audit: { ok: false, events_checked: 2, first_broken_seq: 2 }, decided_on_this: false }));
  const box = (await screen.findByRole("article")).querySelector(".printout-answer-stop");
  expect(box?.textContent).toBe("1 paper is changed or missing. The audit trail does not fit from line 2. The decision was made on an earlier run, proposal or memo.");
});

it("works for a new case and for a policy that is no longer in use", async () => {
  const base = report();
  show(async () => report({ run: null, papers: [], objections: [], decided_on_this: null, case: { ...base.case, last_decision: null } }));
  const text = (await screen.findByRole("article")).textContent;
  expect(text).toContain("Not analysed yet.");
  expect(text).toContain("No decision yet.");
  cleanup();
  show(async () => report({ run: { ...base.run!, policy_name: null, policy_version: null } }));
  expect((await screen.findByRole("article")).textContent).toContain("Another version than the one in use now");
});

it("prints only when the report is there, and shows a refusal", async () => {
  const print = vi.fn();
  vi.stubGlobal("print", print);
  let give: (r: CaseReportView) => void = () => undefined;
  show(() => new Promise((ok) => { give = ok; }));
  const button = screen.getByRole("button", { name: "Print or save as PDF" });
  expect(button).toHaveProperty("disabled", true);
  give(report());
  await screen.findByRole("article");
  await userEvent.click(button);
  expect(print).toHaveBeenCalledTimes(1);
  cleanup();
  show(async () => { throw new ApiError("E-AUTH-003", 403, false, null); });
  expect((await screen.findByRole("alert")).textContent).toContain("E-AUTH-003");
});
