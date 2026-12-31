// T-UI-160..162, 172, 174: the Rules tab (UI guide v2, pages 12, 17, 19): every rule, failed first, then not checked, then
// passed; plain words with the rule id small beside them, type, value and limit in words, a result chip, sources.
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { CaseDetail, PolicyResultView, ReviewPacket } from "../../api/types";
import { ruleValue } from "../../lib/words";
import { RulesTab } from "./RulesTab";

function rule(
  rule_id: string,
  outcome: PolicyResultView["outcome"],
  rule_kind: PolicyResultView["rule_kind"],
  observed_text: string,
  threshold_text: string,
  ev_ids: string[] = [],
): PolicyResultView {
  return { rule_id, outcome, rule_kind, observed_text, threshold_text, ev_ids };
}

const RULES = [
  rule("POL-AMT-001", "PASS", "HARD", "200000000", "LTE 500000000"),
  rule("POL-CON-001", "UNKNOWN", "SOFT", "unknown", "LTE 0.5"),
  rule("POL-REC-001", "FAIL", "SOFT", "True", "IS_FALSE"),
  rule("POL-TEN-001", "PASS", "HARD", "36", "LTE 60"),
  rule("POL-FRD-001", "FAIL", "HARD", "1", "EQ 0", ["ev:2DE144:T:p001:r001", "ev:2DE144:T:p001:r002"]),
];

function show(results: PolicyResultView[], onEvidence = vi.fn()) {
  const packet = { policy_results: results } as unknown as ReviewPacket;
  const view = render(<RulesTab packet={packet} detail={{} as CaseDetail} onEvidence={onEvidence} />);
  return { ...view, onEvidence };
}

function rows(container: HTMLElement): HTMLTableRowElement[] {
  return Array.from(container.querySelectorAll("tbody tr"));
}

describe("RulesTab", () => {
  it("T-UI-160: failed first, then not checked, then passed; hard before soft; words, small id, type, value, limit, result", () => {
    const { container } = show(RULES);
    expect(screen.getByText("2 of 5 passed")).toBeTruthy();
    expect(Array.from(container.querySelectorAll("thead th")).map((th) => th.textContent)).toEqual([
      "Rule",
      "Type",
      "Value",
      "Limit",
      "Result",
      "Sources",
    ]);
    const words = rows(container).map((tr) => tr.querySelector(".rule-words")?.textContent);
    expect(words).toEqual(["Critical fraud flags", "GST matches the bank", "Largest single payer", "Loan amount", "Tenure"]);
    const first = rows(container)[0] as HTMLTableRowElement;
    expect(first.querySelector("code.rule-id")?.textContent).toBe("POL-FRD-001");
    const cells = Array.from(first.querySelectorAll("td")).map((td) => td.textContent);
    const { value, limit } = ruleValue(RULES[4] as PolicyResultView);
    expect(cells.slice(1, 5)).toEqual(["Hard", value, limit, "Failed"]);
    const results = rows(container).map((tr) => tr.querySelector("td.rule-result")?.textContent);
    expect(results).toEqual(["Failed", "Failed", "Not checked", "Passed", "Passed"]);
    expect(rows(container)[3]?.querySelector("td.num")?.textContent).toBe(ruleValue(RULES[0] as PolicyResultView).value);
  });

  it("T-UI-161: sources open the evidence panel with every id of the rule; a rule without sources shows a dash", async () => {
    const { container, onEvidence } = show(RULES);
    const first = rows(container)[0] as HTMLTableRowElement;
    await userEvent.click(within(first).getByRole("button", { name: "2 transactions" }));
    expect(onEvidence).toHaveBeenCalledWith(["ev:2DE144:T:p001:r001", "ev:2DE144:T:p001:r002"]);
    expect(rows(container)[1]?.querySelector("td.rule-sources")?.textContent).toBe("—");
  });

  it("T-UI-162: an id with no words is shown once, as itself; no rules says None.", () => {
    const { container, unmount } = show([rule("POL-NEW-009", "PASS", "SOFT", "1", "EQ 1")]);
    expect(rows(container)[0]?.querySelector("td")?.textContent).toBe("POL-NEW-009");
    unmount();
    show([]);
    expect(screen.getByText("None.")).toBeTruthy();
  });
});

describe("RulesTab polish", () => {
  it("T-UI-172: the 'N of M passed' line has its own class, never the tab number's .tab-count", () => {
    const { container } = show(RULES);
    expect(container.querySelector(".tab-count")).toBeNull();
    expect(container.querySelector("p.rules-count")?.textContent).toBe("2 of 5 passed");
  });

  it("T-UI-174: words in the value and limit columns use the normal font, numbers keep mono", () => {
    const sector = rule("POL-SEC-001", "PASS", "HARD", "TRADING", "NOT_IN [ARMS, CRYPTO, GAMBLING, SPECULATIVE_TRADING]");
    const { container } = show([sector, rule("POL-TEN-001", "PASS", "HARD", "36", "LTE 60")]);
    const [sec, ten] = rows(container);
    const limitOf = (tr?: HTMLTableRowElement) => tr?.querySelector("td.rule-limit") as HTMLElement;
    const valueOf = (tr?: HTMLTableRowElement) => tr?.querySelector("td.rule-value") as HTMLElement;
    expect(limitOf(sec).textContent).toBe("Not arms, crypto, gambling or speculative trading");
    expect(limitOf(sec).classList.contains("rule-text")).toBe(true);
    expect(limitOf(sec).classList.contains("num")).toBe(false);
    expect(valueOf(sec).classList.contains("rule-text")).toBe(true);
    expect(limitOf(ten).classList.contains("num")).toBe(true);
    expect(valueOf(ten).classList.contains("num")).toBe(true);
  });
});

describe("RulesTab, the gap of a failed rule (K5)", () => {
  const FAILED = [
    rule("POL-AMT-001", "FAIL", "HARD", "600000000", "LTE 500000000"),
    rule("POL-DSCR-001", "FAIL", "HARD", "1.19", "GTE 1.25"),
    rule("POL-DSCR-001", "UNKNOWN", "HARD", "unknown", "GTE 1.25"),
    rule("POL-TEN-001", "PASS", "HARD", "36", "LTE 60"),
    rule("POL-FRD-001", "FAIL", "HARD", "1", "EQ 0"),
  ];

  it("shows the gap under the value of a failed rule with a number, and nowhere else", () => {
    const { container } = show(FAILED.filter((r, i) => i !== 2));
    const gaps = Array.from(container.querySelectorAll(".rule-gap")).map((n) => n.textContent);
    expect(gaps).toEqual(["Over the limit by ₹10,00,000", "Short of the limit by 0.06"]);
    for (const gap of Array.from(container.querySelectorAll(".rule-gap"))) {
      expect(gap.closest("td")?.classList.contains("rule-value")).toBe(true); // under the value, in the same cell
    }
    const tenure = rows(container).find((r) => r.textContent?.includes("POL-TEN-001") || r.textContent?.includes("Tenure"));
    expect(tenure?.querySelector(".rule-gap")).toBeNull(); // a pass
    const fraud = rows(container).find((r) => r.textContent?.includes("Critical fraud flags"));
    expect(fraud?.querySelector(".rule-gap")).toBeNull(); // a count that must be exactly 0 has no direction
  });

  it("shows no gap when the value is missing", () => {
    const { container } = show([rule("POL-DSCR-001", "UNKNOWN", "HARD", "unknown", "GTE 1.25")]);
    expect(container.querySelector(".rule-gap")).toBeNull();
    const failedWithout = show([rule("POL-DSCR-001", "FAIL", "HARD", "unknown", "GTE 1.25")]);
    expect(failedWithout.container.querySelectorAll(".rule-gap")).toHaveLength(0);
  });
});
