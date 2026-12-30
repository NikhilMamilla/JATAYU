// K5: how much of the file could be checked, apart from the risk grade. Counts for all, some and none of the rules,
// the rules that could not be checked with the paper each needs, the empty state, and its place on the Summary tab.
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { PolicyResultView, ReviewPacket, WorkflowView } from "../../api/types";
import { ALL_CHECKED_NOTE, completeness, Completeness, NO_RULES, NOT_A_SCORE, RULE_PAPERS } from "./Completeness";
import { SummaryTab } from "./SummaryTab";

afterEach(cleanup);

const IDS = [
  "POL-AMT-001", "POL-TEN-001", "POL-DSCR-001", "POL-BNC-001", "POL-KYC-001", "POL-UDY-001", "POL-SEC-001", "POL-RSK-001",
  "POL-FRD-001", "POL-VIN-001", "POL-BUR-001", "POL-BUR-002", "POL-REC-001", "POL-CSH-001", "POL-CON-001",
];
const SOFT = new Set(["POL-BUR-001", "POL-BUR-002", "POL-REC-001", "POL-CSH-001", "POL-CON-001"]);
const rule = (rule_id: string, outcome: PolicyResultView["outcome"]): PolicyResultView =>
  ({ rule_id, outcome, rule_kind: SOFT.has(rule_id) ? "SOFT" : "HARD", observed_text: "", threshold_text: "", ev_ids: [] }) as unknown as PolicyResultView;
/** All 15 rules; the ones named are UNKNOWN, the rest PASS. */
const rules = (unknown: string[] = [], failed: string[] = []) =>
  IDS.map((id) => rule(id, unknown.includes(id) ? "UNKNOWN" : failed.includes(id) ? "FAIL" : "PASS"));
const ALL = ["BANK_STATEMENT", "FINANCIAL_STATEMENTS", "KYC", "UDYAM", "LOAN_APPLICATION", "GST_RETURN_3B", "BUREAU_REPORT"];

const headline = () => document.querySelector(".rs-headline")?.textContent;
const items = () => [...document.querySelectorAll(".rs-missing-papers li")].map((li) => li.textContent ?? "");

describe("how many rules could be checked", () => {
  it("all 15: says so, and that this is not the same as passing", () => {
    render(<Completeness results={rules()} documents={ALL} />);
    expect(headline()).toBe("15 of 15 rules could be checked.");
    expect(screen.getByText(ALL_CHECKED_NOTE)).toBeTruthy();
    expect(items()).toEqual([]);
  });
  it("11 of 15: counts the rules that could not be checked", () => {
    render(<Completeness results={rules(["POL-BNC-001", "POL-CON-001", "POL-VIN-001", "POL-BUR-001"])} documents={ALL} />);
    expect(headline()).toBe("11 of 15 rules could be checked.");
    expect(items()).toHaveLength(4);
  });
  it("a rule that failed was checked", () => {
    render(<Completeness results={rules(["POL-BNC-001"], ["POL-FRD-001", "POL-DSCR-001"])} documents={ALL} />);
    expect(headline()).toBe("14 of 15 rules could be checked.");
    expect(items()).toHaveLength(1);
  });
  it("none of them", () => {
    render(<Completeness results={rules(IDS)} documents={[]} />);
    expect(headline()).toBe("0 of 15 rules could be checked.");
    expect(items()).toHaveLength(15);
  });
  it("one rule, in the singular", () => {
    render(<Completeness results={[rule("POL-KYC-001", "UNKNOWN")]} documents={[]} />);
    expect(headline()).toBe("0 of 1 rule could be checked.");
    expect(screen.getByText("The rule that could not be checked")).toBeTruthy();
  });
  it("no rules yet: the empty state, no number", () => {
    render(<Completeness results={[]} documents={[]} />);
    expect(screen.getByText(NO_RULES)).toBeTruthy();
    expect(headline()).toBeUndefined();
  });
  it("completeness() agrees: hard rules first, then soft, each in the policy's order", () => {
    const c = completeness(rules(["POL-CON-001", "POL-BNC-001", "POL-AMT-001", "POL-BUR-001"]));
    expect(c.checked).toBe(11);
    expect(c.total).toBe(15);
    expect(c.notChecked.map((r) => r.rule_id)).toEqual(["POL-AMT-001", "POL-BNC-001", "POL-BUR-001", "POL-CON-001"]);
  });
});

describe("the rules that could not be checked, and the paper for each", () => {
  it("names each rule in words and the paper that would let it be checked", () => {
    render(<Completeness results={rules(["POL-BNC-001", "POL-BUR-001"])} documents={ALL} />);
    const [bounces, bureau] = items();
    expect(bounces).toContain("Cheque bounces.");
    expect(bounces).toContain("The bank statements of the last 6 months, with no month missing.");
    expect(bureau).toContain("Credit score.");
    expect(bureau).toContain("The credit bureau report.");
  });
  it("says which of those papers were not received", () => {
    render(<Completeness results={rules(["POL-FRD-001"])} documents={["BANK_STATEMENT"]} />);
    expect(items()[0]).toContain("Not received: GST return (GSTR-3B).");
  });
  it("when the papers are here, does not say they are missing", () => {
    render(<Completeness results={rules(["POL-BNC-001"])} documents={ALL} />);
    expect(items()[0]).not.toContain("Not received");
    expect(items()[0]).toContain("These papers are here");
  });
  it("when the list of papers has not loaded, says that and names none as missing", () => {
    render(<Completeness results={rules(["POL-BNC-001"])} documents={null} />);
    expect(items()[0]).not.toContain("Not received");
    expect(screen.getByText(/The list of papers has not loaded/)).toBeTruthy();
  });
  it("a rule that is not in the table says to look at the Rules tab", () => {
    render(<Completeness results={[rule("POL-NEW-001", "UNKNOWN")]} documents={ALL} />);
    expect(items()[0]).toContain("Open the Rules tab");
  });
  it("has a line for every rule it can be shown", () => {
    for (const id of IDS) expect(RULE_PAPERS[id], id).toBeTruthy();
  });
  it("a hard and a soft rule are told apart in words", () => {
    render(<Completeness results={rules(["POL-BNC-001", "POL-BUR-001"])} documents={ALL} />);
    const [hard, soft] = items();
    expect(hard).toContain("Hard rule");
    expect(soft).toContain("Soft rule");
  });
});

describe("never mixed with the risk grade", () => {
  it("says it is not a score, shows no grade, no percentage and no verdict", () => {
    render(<Completeness results={rules(["POL-BNC-001"])} documents={ALL} />);
    const text = document.querySelector(".rs-complete")?.textContent ?? "";
    expect(text).toContain(NOT_A_SCORE);
    expect(text).not.toMatch(/%|grade [A-E]\b|\bsafe\b|\bgood\b|\bbad\b/i);
  });
  it("on the Summary tab it is a box of its own, apart from the key box and the rules", () => {
    const packet = {
      case_version: 1, run_no: 1, status: "AWAITING_APPROVAL", cam: { sentences: [], limitations: [], deleted_count: 0 }, objections: [], findings: [], metrics: [],
      policy_results: rules(["POL-BNC-001"]),
      proposal: { binding_constraint: "REQUESTED", risk_grade: "A", amount_paise: 200_000_000, tenure_months: 36, rate_bp: 1100, emi_paise: 6_547_744 },
      blocking: { open_hard: 0, blocked: true },
    } as unknown as ReviewPacket;
    const workflow = { documents: ALL.map((doc_type) => ({ doc_type })) } as unknown as WorkflowView;
    const { container } = render(<SummaryTab packet={packet} detail={{} as never} onEvidence={vi.fn()} workflow={workflow} onTab={vi.fn()} />);
    const box = container.querySelector(".rs-complete") as HTMLElement;
    expect(box).toBeTruthy();
    expect(within(box).getByText("14 of 15 rules could be checked.")).toBeTruthy();
    expect(box.querySelector(".keybox")).toBeNull();
    expect(box.textContent).not.toContain("grade A");
    expect(container.querySelector(".keybox")?.textContent).not.toContain("could be checked");
  });
});
