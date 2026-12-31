import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useParams } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";

import { findingSentence } from "../lib/words";
import { ChainTrial } from "./AuditPage";
import { ReuseNote, ToolsTab, WhatIf } from "./case/ToolsTab";
import { Compare } from "./ComparePage";
import { Log, replayWait } from "./LogPage";

afterEach(cleanup);
const packet = (amount: number, grade: string) => ({ status: "AWAITING_APPROVAL", proposal: { amount_paise: amount, tenure_months: 36, risk_grade: grade, emi_paise: 100, rate_bp: 1100 }, policy_results: [], metrics: [], findings: [], objections: [], blocking: { blocked: false, open_objections: 0 } });
const plan = { rate_bps: 1100, emi_paise: 6547744, cover_text: "1.44", cover_needed: "1.25", fits_cover: true, fits_cap: true, largest_paise: 254000000, blocked: true, cap_paise: 500000000, tenures_months: [], ev_ids: [] };

it("shows the what-if figures and says that a blocked case stays blocked", async () => {
  const getPlan = vi.fn(async () => plan);
  render(<WhatIf caseId="C1" packet={packet(200000000, "A") as never} client={{ getPlan } as never} onEvidence={() => {}} />);
  expect(await screen.findByText("1.44 times")).toBeTruthy();
  expect(getPlan).toHaveBeenCalledWith("C1", 200000000, 36, 0);
  expect(screen.getByText(/stays blocked whatever the amount is/)).toBeTruthy();
});

const sales = { pct: 0, month_paise: 100000000, months: 12, lost_paise: 0, cover_text: "2.24", holds: true, holds_until_pct: 13, strict_until_pct: 4 };
const showFall = (over: object | null) => {
  const getPlan = vi.fn(async (_c: string, _a: number, _m: number, pct: number) => ({ ...plan, sales: over && { ...sales, pct, ...over } }));
  render(<WhatIf caseId="C1" packet={packet(200000000, "A") as never} client={{ getPlan } as never} onEvidence={() => {}} />);
  return getPlan;
};

it("falling sales: starts at 0, says where the loan breaks, and asks again when the slider moves", async () => {
  const getPlan = showFall({});
  expect(await screen.findByText("If the costs fall with the sales, the loan holds until sales fall by about 13%.")).toBeTruthy();
  expect(screen.getByText("The loan still holds")).toBeTruthy();
  expect(screen.getByText("If no cost falls at all, only until about 4%. The truth lies between the two.")).toBeTruthy();
  expect(document.body.textContent).not.toMatch(/Challenger/);
  const slider = screen.getByRole("slider", { name: /Sales fall by/ }) as HTMLInputElement;
  expect([slider.value, slider.min, slider.max, slider.step]).toEqual(["0", "0", "50", "5"]);
  fireEvent.change(slider, { target: { value: "15" } });
  await waitFor(() => expect(getPlan).toHaveBeenLastCalledWith("C1", 200000000, 36, 15));
});

it.each([
  [{ holds_until_pct: 50 }, "If the costs fall with the sales, the loan holds even if half of the sales are gone."],
  [{ strict_until_pct: 0 }, "If no cost falls at all, it breaks as soon as sales fall by 1%. The truth lies between the two."],
  [{ strict_until_pct: null }, "How it is if no cost falls can't be said: the bank shows less sales in a year than the free cash on paper."],
  [{ holds: false, holds_until_pct: null, strict_until_pct: null }, "It does not hold today, so there is nothing to test."],
  [{ holds_until_pct: 0 }, "This loan breaks as soon as sales fall by 1%."],
])("falling sales: %o", async (over, text) => {
  showFall(over);
  expect(await screen.findByText(text)).toBeTruthy();
});

it("shows no slider for falling sales when the sales are not known", async () => {
  showFall(null);
  expect(await screen.findByText(/sales of an average month are not known/)).toBeTruthy();
  expect(screen.queryByRole("slider", { name: /Sales fall by/ })).toBeNull();
});

it("shows the questions and the shared company; the letter has moved to the message box", async () => {
  const brief = { asks: [{ question: "Who owns Kavya?", why: "Money came back.", ev_ids: [] }], papers: ["x"], links: [{ party: "KAVYA AGENCIES", other_case_id: "C2", other_name: "Ganga", also_circle_here: false, payments: 2, paise: 50000000, ev_ids: [] }], reuse: [] };
  render(<MemoryRouter><ToolsTab caseId="C1" packet={null} brief={brief as never} client={{ listCases: async () => ({ items: [] }) } as never} onEvidence={() => {}} /></MemoryRouter>);
  expect(screen.getByText("Who owns Kavya?")).toBeTruthy();
  expect(screen.getByText(/2 payments/)).toBeTruthy();
  expect(screen.queryByRole("textbox")).toBeNull();
});

it("warns, naming the other case, when a paper was used before, and says that it blocks nothing", () => {
  const brief = { asks: [], papers: [], links: [], reuse: [
    { other_case_id: "C2", other_name: "Ganga", doc_type: "UDYAM", how: "SAME_FILE", detail: null, same_business: false, statement_ev_id: null },
    { other_case_id: "C3", other_name: "Hari", doc_type: "BANK_STATEMENT", how: "SAVED_AGAIN", detail: null, same_business: false, statement_ev_id: null },
    { other_case_id: "C4", other_name: "Indu", doc_type: "KYC", how: "SAME_PAN", detail: "XXXXXX201X", same_business: false, statement_ev_id: null },
    { other_case_id: "C5", other_name: "Jaya", doc_type: "BANK_STATEMENT", how: "SAME_ACCOUNT", detail: "4417", same_business: false, statement_ev_id: null },
  ] };
  render(<MemoryRouter><ToolsTab caseId="C1" packet={null} brief={brief as never} client={{ listCases: async () => ({ items: [] }) } as never} onEvidence={() => {}} /></MemoryRouter>);
  const text = screen.getByRole("alert").textContent;
  expect(text).toContain("Seen in another case");
  expect(text).toContain("The Udyam certificate is the very same file as in Ganga.");
  expect(text).toContain("The PAN XXXXXX201X on the KYC record also belongs to the applicant of Indu. Two businesses, one PAN.");
  expect(text).toContain("The same account may be used here and in Jaya: same bank, same branch, last four digits 4417. The full number is not stored, so check it.");
  expect(screen.getByRole("button", { name: "Ganga" })).toBeTruthy();
  expect(screen.getByText(/very same file/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "Hari" })).toBeTruthy();
  expect(screen.getByText(/blocks nothing/)).toBeTruthy();
});

it("says calmly that the same business has another case", () => {
  const brief = { asks: [], papers: [], links: [], reuse: [{ other_case_id: "C2", other_name: "Ganga", doc_type: "KYC", how: "SAME_PAN", detail: "XXXXXX201X", same_business: true, statement_ev_id: null }] };
  render(<MemoryRouter><ToolsTab caseId="C1" packet={null} brief={brief as never} client={{ listCases: async () => ({ items: [] }) } as never} onEvidence={() => {}} /></MemoryRouter>);
  expect(screen.queryByRole("alert")).toBeNull();
  expect(screen.getByText(/This business has another case here/).textContent).toContain("Ganga");
});

it("shows no warning when no other case used the statement", () => {
  const brief = { asks: [], papers: [], links: [], reuse: [] };
  render(<MemoryRouter><ToolsTab caseId="C1" packet={null} brief={brief as never} client={{ listCases: async () => ({ items: [] }) } as never} onEvidence={() => {}} /></MemoryRouter>);
  expect(screen.queryByRole("alert")).toBeNull();
});

it("marks only the rows that differ", async () => {
  const client = { listCases: async () => { throw new Error("no list"); }, getCase: async (id: string) => ({ case_id: id, applicant_label: id, status: "AWAITING_APPROVAL" }), getReview: async (id: string) => packet(200000000, id === "A" ? "A" : "E") };
  render(<MemoryRouter><Compare left="A" right="B" client={client as never} /></MemoryRouter>);
  expect((await screen.findByRole("row", { name: /^Risk grade ?Differs A E$/ })).className).toBe("compare-differs");
  expect(screen.getByRole("row", { name: /^EMI ?Same/ }).className).toBe("");
  expect(screen.getByRole("columnheader", { name: /row differs/ }).textContent).toBe("1row differs");
  await userEvent.click(screen.getByRole("button", { name: "Only differences" }));
  expect(screen.queryByRole("row", { name: /^EMI/ })).toBeNull();
  expect(screen.queryByText("The loan")).toBeNull(); // a group without a difference has no heading either
  expect(screen.getByRole("row", { name: /^Risk grade/ })).toBeTruthy();
});

it("compares with another case that is chosen here, and never offers the case itself", async () => {
  const client = {
    getCase: async (id: string) => ({ case_id: id, applicant_label: id, status: "AWAITING_APPROVAL" }),
    getReview: async () => packet(200000000, "A"),
    listCases: async () => ({ items: ["A", "B", "C"].map((id) => ({ case_id: id, applicant_label: id })), page: 1, page_size: 100, total: 3, synthetic: true }),
  };
  const Routed = () => { const { left = "", right = "" } = useParams(); return <Compare left={left} right={right} client={client as never} />; };
  render(<MemoryRouter initialEntries={["/compare/A/B"]}><Routes><Route path="/compare/:left/:right" element={<Routed />} /></Routes></MemoryRouter>);
  const choose = await screen.findByRole("combobox", { name: "Compare with" });
  await waitFor(() => expect(within(choose).getAllByRole("option").map((o) => (o as HTMLOptionElement).value)).toEqual(["B", "C"]));
  await userEvent.selectOptions(choose, "C");
  expect(await screen.findByRole("link", { name: "C" })).toBeTruthy();
  expect(screen.queryByRole("link", { name: "B" })).toBeNull();
});

it("tells where the audit check stopped, and that the last line is the weak one", async () => {
  render(<ChainTrial client={{ tryAudit: async () => ({ events: 9, changed_seq: 9, action: "CASE_CREATED", before: null, after: "x", found_at: 9, found_at_with_new_code: null }) }} />);
  await userEvent.click(screen.getByRole("button", { name: "Show me" }));
  expect(await screen.findByText("Caught at line 9. Its seal no longer matches.")).toBeTruthy();
  expect(screen.getByText(/it is the last line/)).toBeTruthy();
});

it("plays a finished log again from the first line", async () => {
  const lines = [0, 10, 20].map((after_ms) => ({ after_ms, agent: "intake", kind: "GRADE", count: 1, text: "", to: null }));
  render(<MemoryRouter><Log caseId="C1" client={{ getActivity: async () => ({ run_no: 1, status: "AWAITING_APPROVAL", total_ms: 20, lines }) } as never} /></MemoryRouter>);
  await userEvent.click(await screen.findByRole("button", { name: "Watch it again" }));
  expect(screen.getAllByText("Gave the risk grade").length).toBeLessThan(3);
  expect(replayWait(lines as never, 1)).toBeLessThanOrEqual(1200);
});

it("says a gap between bank and GST in percent and months", () => {
  expect(findingSentence("GST against bank for FY2025-26-Q1: 1863 bp apart, tolerance 1000 bp (BANK_ABOVE_GST).")).toBe("GST against bank for April to June 2025: 18.63% apart, and only 10% is allowed. The bank shows more than the GST return.");
  expect(findingSentence("Money came back.")).toBe("Money came back.");
});

it("all papers of another case are said in one line for each case", async () => {
  const same = (other_case_id: string, doc_type: string) => ({ other_case_id, other_name: "Ganga", doc_type, how: "SAME_FILE", detail: null, same_business: false, statement_ev_id: null });
  const reuse = ["BANK_STATEMENT", "GST_RETURN_3B", "KYC"].map((d) => same("C2", d)).concat(same("C3", "KYC")) as never;
  render(<MemoryRouter><ReuseNote reuse={reuse} /></MemoryRouter>);
  expect(screen.getAllByRole("listitem").map((x) => x.textContent)).toEqual([
    "3 papers are the very same files as in Ganga: the bank statement, the GST return and the KYC record.",
    "The KYC record is the very same file as in Ganga.",
  ]);
});

it("says that a bank statement nearly matches one in another case, how near, and what to ask (H5)", () => {
  const brief = { asks: [], papers: [], links: [], reuse: [
    { other_case_id: "C6", other_name: "Kiran", doc_type: "BANK_STATEMENT", how: "NEARLY_SAME", detail: "13 of 14", same_business: false, statement_ev_id: null },
    { other_case_id: "C3", other_name: "Hari", doc_type: "BANK_STATEMENT", how: "SAVED_AGAIN", detail: null, same_business: false, statement_ev_id: null },
  ] };
  render(<MemoryRouter><ToolsTab caseId="C1" packet={null} brief={brief as never} client={{ listCases: async () => ({ items: [] }) } as never} onEvidence={() => {}} /></MemoryRouter>);
  const text = screen.getByRole("alert").textContent ?? "";
  expect(text).toContain("The bank statement nearly matches the one in Kiran: same bank and last four digits, and 13 of 14 rows have the same date, direction and amount. Ask which one is the real one.");
  expect(text).toContain("The bank statement matches the one in Hari: same bank, last four digits, period, and first and last rows, saved as another file.");
  expect(text).toContain("blocks nothing");
});
