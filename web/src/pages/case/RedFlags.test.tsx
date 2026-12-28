// K3: the red flags at the top of the Summary tab: the most serious things first, built only from the packet's
// structured data. Each line opens the tab or the evidence it comes from.
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { FindingView, PolicyResultView, WorkflowView } from "../../api/types";
import { objection } from "./objectionFixtures";
import { RedFlags, redFlags } from "./RedFlags";

afterEach(cleanup);

const rule = (rule_id: string, outcome: PolicyResultView["outcome"], rule_kind: PolicyResultView["rule_kind"] = "HARD"): PolicyResultView =>
  ({ rule_id, outcome, rule_kind, observed_text: "", threshold_text: "", ev_ids: [] }) as unknown as PolicyResultView;

const finding = (over: Partial<FindingView> = {}): FindingView =>
  ({ finding_id: "F1", agent: "fraud", code: "CIRCULAR_TRADING", severity: "CRITICAL", text: "Money went round and came back.", ev_ids: ["ev:AAAAAA:T:p001:r001"], ...over }) as FindingView;

const papers = (types: string[]) => ({ documents: types.map((doc_type) => ({ doc_type })) }) as unknown as WorkflowView;
const ALL = ["BANK_STATEMENT", "FINANCIAL_STATEMENTS", "KYC", "UDYAM", "LOAN_APPLICATION", "GST_RETURN_3B"];

const lines = (flags: ReturnType<typeof redFlags>) => flags.map((f) => `${f.tier}:${f.word}:${f.text}`);

describe("redFlags", () => {
  it("puts hard rules first, then blocking objections, then serious fraud findings, then missing papers", () => {
    const flags = redFlags({
      policy_results: [rule("POL-DSCR-001", "FAIL")],
      objections: [objection({ text: "Row 3 of the bank statement does not add up.", code: "CHK_CONTRADICTION" })],
      findings: [finding()],
      documents: ["BANK_STATEMENT"],
    });
    expect(flags.map((f) => f.tier)).toEqual([1, 2, 3, 4, 4, 4, 4, 4]);
    expect(flags[0]?.word).toBe("Failed");
    expect(flags[1]?.word).toBe("Blocks the loan");
    expect(flags[2]?.word).toBe("Critical");
    expect(flags[3]?.text).toBe("Financial statements");
  });

  it("puts a failed hard rule before one that could not be checked, and ignores soft and passed rules", () => {
    const flags = redFlags({
      policy_results: [rule("POL-VIN-001", "UNKNOWN"), rule("POL-CSH-001", "FAIL", "SOFT"), rule("POL-KYC-001", "PASS"), rule("POL-DSCR-001", "FAIL")],
      objections: [],
      findings: [],
      documents: ALL,
    });
    expect(lines(flags)).toEqual(["1:Failed:Cover after the loan", "1:Not checked:Years in business"]);
  });

  it("leaves out an answered objection, one that can be answered and one a rule already says", () => {
    const flags = redFlags({
      policy_results: [],
      objections: [
        objection({ blocker_class: "OVERRIDABLE", text: "A." }),
        objection({ status: "CLEARED", text: "B." }),
        objection({ code: "CHK_POLICY_HARD", text: "HARD policy rule POL-DSCR-001 did not pass." }),
        objection({ code: "CHK_CONTRADICTION", text: "Row 3 of the bank statement does not add up." }),
      ],
      findings: [],
      documents: ALL,
    });
    expect(flags).toHaveLength(1);
    expect(flags[0]?.text).toBe("Row 3 of the bank statement does not add up.");
  });

  it("counts a sentence that comes many times as one line with its number", () => {
    const flags = redFlags({
      policy_results: [],
      objections: Array.from({ length: 14 }, () => objection({ code: "CHK_CONTRADICTION", text: "Row 3 of the bank statement does not add up." })),
      findings: [],
      documents: ALL,
    });
    expect(flags).toHaveLength(1);
    expect(flags[0]?.count).toBe(14);
  });

  it("keeps only fraud findings of high or critical severity, the worst first", () => {
    const flags = redFlags({
      policy_results: [],
      objections: [],
      findings: [
        finding({ finding_id: "F-low", severity: "LOW", code: "POSSIBLE_SAME_PARTY", text: "Two names may be one." }),
        finding({ finding_id: "F-high", severity: "HIGH", code: "GST_BANK_MISMATCH", text: "Bank and GST differ." }),
        finding({ finding_id: "F-crit", severity: "CRITICAL" }),
        finding({ finding_id: "F-policy", agent: "policy", severity: "CRITICAL", code: "POLICY_HARD_FAIL", text: "Rule failed." }),
      ],
      documents: ALL,
    });
    expect(flags.map((f) => f.key)).toEqual(["finding-F-crit", "finding-F-high"]);
  });

  it("is empty when nothing is wrong, and does not guess about papers it knows nothing of", () => {
    expect(redFlags({ policy_results: [], objections: [], findings: [], documents: ALL })).toEqual([]);
    expect(redFlags({ policy_results: [], objections: [], findings: [], documents: null })).toEqual([]);
  });

  it("gives the same lines for the same packet", () => {
    const input = { policy_results: [rule("POL-DSCR-001", "FAIL")], objections: [objection()], findings: [finding()], documents: ["KYC"] };
    expect(lines(redFlags(input))).toEqual(lines(redFlags(input)));
  });
});

describe("RedFlags", () => {
  const base = { policy_results: [], objections: [], findings: [] };

  it("says what is true and does not call the case safe or clean when nothing is wrong", () => {
    render(<RedFlags {...base} workflow={papers(ALL)} onTab={vi.fn()} onEvidence={vi.fn()} />);
    expect(screen.getByText("No blocking problem found. Read the findings before you decide.")).toBeTruthy();
    expect(document.body.textContent).not.toMatch(/\bsafe\b|\bclean\b/i);
  });

  it("says that the papers could not be checked when the list of papers has not come", () => {
    render(<RedFlags {...base} workflow={null} onTab={vi.fn()} onEvidence={vi.fn()} />);
    expect(screen.getByText("No blocking problem found. Read the findings before you decide.")).toBeTruthy();
    expect(screen.getByText("The list of papers has not loaded, so missing papers were not checked.")).toBeTruthy();
  });

  it("opens the rules, the objections, the evidence and the documents from their lines", async () => {
    const onTab = vi.fn();
    const onEvidence = vi.fn();
    render(
      <RedFlags
        policy_results={[rule("POL-DSCR-001", "FAIL")]}
        objections={[objection({ code: "CHK_CONTRADICTION", text: "Row 3 of the bank statement does not add up." })]}
        findings={[finding()]}
        workflow={papers(["BANK_STATEMENT"])}
        onTab={onTab}
        onEvidence={onEvidence}
      />,
    );
    const items = screen.getAllByRole("listitem");
    expect(items[0]?.textContent).toContain("Cover after the loan");
    await userEvent.click(screen.getByRole("button", { name: /^Open the rules/ }));
    expect(onTab).toHaveBeenLastCalledWith("rules");
    await userEvent.click(screen.getByRole("button", { name: /^Open the objections/ }));
    expect(onTab).toHaveBeenLastCalledWith("objections");
    await userEvent.click(screen.getByRole("button", { name: "1 transaction" }));
    expect(onEvidence).toHaveBeenCalledWith(["ev:AAAAAA:T:p001:r001"]);
    await userEvent.click(screen.getAllByRole("button", { name: /^Open the documents/ })[0] as HTMLElement);
    expect(onTab).toHaveBeenLastCalledWith("documents");
  });

  it("shows every line, with the words Failed, Not checked or Missing as text and not only as colour", () => {
    render(
      <RedFlags
        policy_results={[rule("POL-DSCR-001", "FAIL"), rule("POL-VIN-001", "UNKNOWN")]}
        objections={[]}
        findings={[]}
        workflow={papers(ALL.slice(1))}
        onTab={vi.fn()}
        onEvidence={vi.fn()}
      />,
    );
    const text = screen.getAllByRole("listitem").map((li) => li.textContent);
    expect(text[0]).toMatch(/^Failed/);
    expect(text[1]).toMatch(/^Not checked/);
    expect(text[2]).toMatch(/^Missing/);
  });
});
