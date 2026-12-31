// R2: the decision certificate. Four checks in words, never colour alone; nothing green while loading or after an
// error; what was not checked in its own box; one page to print.
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";

import type { CertificateView } from "../../api/types";
import { ApiError } from "../../errors";
import { Certificate, CertificateLink } from "./Certificate";

const checks = (bad: CertificateView["checks"][number]["name"] | null = null): CertificateView["checks"] =>
  (["PROPOSAL_HASH", "MEMO_HASH", "AUDIT_LOG", "APPROVER_AND_TIME"] as const).map((name) => ({
    name,
    result: name === bad ? "DOES_NOT_MATCH" : "MATCH",
    says: name === bad ? `The stored ${name} gives another fingerprint than the one approved.` : `The stored ${name} gives the approved fingerprint.`,
  }));

const cert = (over: Partial<CertificateView> = {}): CertificateView => ({
  note: "This is an integrity check, not a digital signature.",
  case_id: "CASE-C1",
  business: "Meruva <b>Textiles</b>",
  decision_id: "DEC-1",
  decision: "APPROVE",
  run_no: 1,
  decided_by: "officer2",
  decided_by_role: "officer",
  decided_at: "2026-12-28T05:00:00Z",
  terms: { amount_paise: 20_00_000_00, months: 36, rate_bp: 1100, emi_paise: 65_477_44, grade: "A" },
  policy_hash: "f".repeat(64),
  policy_name: "synthetic",
  policy_version: 3,
  policy_note: "The policy file loaded now is the one this run was pinned to.",
  rules: [
    { rule_id: "POL-AMT-001", kind: "HARD", outcome: "PASS", value_shown: "200000000", threshold_shown: "LTE 500000000" },
    { rule_id: "POL-BUR-001", kind: "SOFT", outcome: "UNKNOWN", value_shown: "unknown", threshold_shown: "GTE 650" },
  ],
  proposal_hash: "a".repeat(64),
  memo_hash: "b".repeat(64),
  checks: checks(),
  all_match: true,
  covers: ["The approved loan: the stored loan still gives the fingerprint the officer approved."],
  does_not_cover: ["The stored rule results: they are shown as stored."],
  not_checked: [],
  ...over,
});

const show = (load: () => Promise<CertificateView>) =>
  render(<MemoryRouter><Certificate caseId="CASE-C1" client={{ getCertificate: load }} /></MemoryRouter>);
const green = () => document.querySelectorAll(".printout-answer-pass, .cert-match");
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it("says in words that all four checks match, with who decided, the terms and the short codes", async () => {
  show(async () => cert());
  const paper = await screen.findByRole("article", { name: "Decision certificate" });
  const text = paper.textContent ?? "";
  expect(text).toContain("All four checks match.");
  expect(within(paper).getAllByText("Matches")).toHaveLength(4);
  for (const part of ["Meruva <b>Textiles</b>", "Approved", "officer2", "₹20,00,000", "36 months", "11% a year", "POL-AMT-001", "₹50,00,000 or less", "Passed", "POL-BUR-001", "Could not be checked"]) expect(text, part).toContain(part);
  expect(text).toContain("aaaaaaaaaaaa");
  expect(text).not.toContain("500000000"); // amounts in rupees, never raw paise
  expect(within(paper).getAllByText("a".repeat(64), { exact: false }).length).toBeGreaterThan(0); // the full code, one click away
  expect(text).toContain("This is an integrity check, not a digital signature.");
});

it("says which check does not match and what failed, and shows nothing as matching at the top", async () => {
  show(async () => cert({ checks: checks("MEMO_HASH"), all_match: false }));
  const paper = await screen.findByRole("article", { name: "Decision certificate" });
  const top = paper.querySelector(".printout-answer");
  expect(top?.className).toContain("printout-answer-stop");
  expect(top?.textContent).toContain("1 check does not match: The memo.");
  const row = within(paper).getByRole("row", { name: /The memo/ });
  expect(row.textContent).toContain("Does not match");
  expect(row.textContent).toContain("The stored MEMO_HASH gives another fingerprint than the one approved.");
  expect(within(paper).getAllByText("Matches")).toHaveLength(3);
});

it("shows no match while it loads and none after an error", async () => {
  let give: (c: CertificateView) => void = () => undefined;
  show(() => new Promise((ok) => { give = ok; }));
  expect(screen.getByRole("status")).toBeTruthy(); // the loader; its words appear after a moment
  expect(screen.queryByText(/match/i)).toBeNull();
  expect(green()).toHaveLength(0);
  expect(screen.getByRole("button", { name: "Print or save as PDF" })).toHaveProperty("disabled", true);
  give(cert());
  await screen.findByRole("article");
  cleanup();
  show(async () => { throw new ApiError("E-API-008", 409, false, null); });
  expect((await screen.findByRole("alert")).textContent).toContain("E-API-008");
  expect(screen.queryByText(/Matches|All four checks/)).toBeNull();
  expect(green()).toHaveLength(0);
});

it("puts what was not checked in its own box, so four matches do not look like a clean case", async () => {
  show(async () => cert({ not_checked: [
    { what: "POL-BNC-001", why: "NOT_CHECKED_RULE", text: "Returned cheques could not be counted over 6 months." },
    { what: "CIRCULAR_TRADING", why: "NOT_CHECKED_SEARCH", text: "The circle search stopped at its step limit." },
  ] }));
  const paper = await screen.findByRole("article", { name: "Decision certificate" });
  expect(paper.querySelector(".printout-answer")?.textContent).toBe("All four checks match. 2 things were not checked: see the box below.");
  const box = within(paper).getByRole("region", { name: "Not checked" });
  expect(box.textContent).toContain("POL-BNC-001");
  expect(box.textContent).toContain("Returned cheques could not be counted over 6 months.");
  expect(box.textContent).toContain("The circle search stopped at its step limit.");
});

it("prints once the certificate is there", async () => {
  const print = vi.fn();
  vi.stubGlobal("print", print);
  show(async () => cert());
  await screen.findByRole("article");
  await userEvent.click(screen.getByRole("button", { name: "Print or save as PDF" }));
  expect(print).toHaveBeenCalledTimes(1);
});

it("a rejected case has no loan terms and says so", async () => {
  show(async () => cert({ decision: "REJECT", terms: null }));
  const paper = await screen.findByRole("article", { name: "Decision certificate" });
  expect(paper.textContent).toContain("Rejected");
  expect(paper.textContent).toContain("No loan was approved.");
});

it("an approval whose stored loan changed shows no terms and says why, never that no loan was approved", async () => {
  show(async () => cert({ terms: null, checks: checks("PROPOSAL_HASH"), all_match: false }));
  const paper = await screen.findByRole("article", { name: "Decision certificate" });
  expect(paper.textContent).toContain("Not shown: the stored loan no longer gives the fingerprint that was approved.");
  expect(paper.textContent).not.toContain("No loan was approved.");
});

it("links to the certificate of a case", () => {
  render(<MemoryRouter><CertificateLink caseId="CASE 1" /></MemoryRouter>);
  expect(screen.getByRole("link", { name: "Decision certificate" }).getAttribute("href")).toBe("/cases/CASE%201/certificate");
});

it("says a case has no decision yet, in words, with nothing green and Print off", async () => {
  show(async () => { throw new ApiError("E-API-008", 409, false, "req-1", { reason: "NO_DECISION" }); });
  expect(await screen.findByText("This case has no decision yet. A certificate is made when an officer decides.")).toBeTruthy();
  expect(screen.queryByText(/not possible in the case's current state/)).toBeNull();
  expect(screen.queryByText(/Matches|All four checks/)).toBeNull();
  expect(green()).toHaveLength(0);
  expect(screen.getByRole("button", { name: "Print or save as PDF" })).toHaveProperty("disabled", true);
});

it("shows two identical not-checked items twice, without a React key warning", async () => {
  const warn = vi.spyOn(console, "error").mockImplementation(() => {});
  const same = { what: "POL-BNC-001", why: "NOT_CHECKED_RULE", text: "Returned cheques could not be counted over 6 months." } as const;
  show(async () => cert({ not_checked: [same, { ...same }] }));
  const box = await screen.findByRole("region", { name: "Not checked" });
  expect(within(box).getAllByText(/Returned cheques could not be counted/)).toHaveLength(2);
  expect(warn.mock.calls.filter((c) => String(c[0]).includes("same key"))).toHaveLength(0);
});
